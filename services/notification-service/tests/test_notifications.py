import json
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pika
from bson import ObjectId
from fastapi.testclient import TestClient
from pymongo.errors import AutoReconnect

from app.api import actor
from app.events import DEAD, RETRY, Consumer, Event, persist
from app.main import app

OWNER = uuid4()


def payload():
    timestamp = datetime.now(timezone.utc).isoformat()
    return {
        "event_id": str(uuid4()), "event_type": "loan.created", "event_version": 1,
        "occurred_at": timestamp, "source": "loan-service", "correlation_id": str(uuid4()),
        "data": {"loan_id": str(uuid4()), "user_id": str(OWNER), "book_id": "ab" * 12, "book_title": "Atlas",
                 "borrowed_at": timestamp, "due_at": timestamp},
    }


def test_notification_creation_and_duplicate_upsert():
    event = Event.model_validate(payload())
    collection = Mock()
    collection.update_one.side_effect = [SimpleNamespace(upserted_id=ObjectId()), SimpleNamespace(upserted_id=None)]
    assert persist(collection, event)
    assert not persist(collection, event)
    query, update = collection.update_one.call_args.args
    assert query == {"event_id": str(event.event_id)}
    assert update["$setOnInsert"]["type"] == "BOOK_BORROWED"


def test_invalid_messages_are_forwarded_to_dead_queue_and_only_then_acked():
    collection, broker = Mock(), Mock()
    consumer = Consumer("amqp://guest:guest@127.0.0.1:5672/%2F", collection)
    consumer.process(broker, SimpleNamespace(delivery_tag=1), pika.BasicProperties(), b"invalid")
    assert broker.method_calls[0].args[:2] == ("", DEAD)
    assert broker.method_calls[1].args == (1,)
    collection.update_one.assert_not_called()


def test_storage_failures_use_retry_queue_before_dead_lettering():
    collection, broker = Mock(), Mock()
    collection.update_one.side_effect = AutoReconnect("offline")
    consumer = Consumer("amqp://guest:guest@127.0.0.1:5672/%2F", collection)
    body = json.dumps(payload()).encode()
    consumer.process(broker, SimpleNamespace(delivery_tag=1), pika.BasicProperties(), body)
    assert broker.basic_publish.call_args.args[:2] == ("", RETRY)
    assert broker.basic_publish.call_args.kwargs["properties"].headers["libraflow-attempt"] == 1
    consumer.process(broker, SimpleNamespace(delivery_tag=2), pika.BasicProperties(headers={"libraflow-attempt": 3}), body)
    assert broker.basic_publish.call_args.args[:2] == ("", DEAD)
    assert broker.basic_ack.call_count == 2


def test_unconfirmed_republish_does_not_acknowledge():
    collection, broker = Mock(), Mock()
    broker.basic_publish.side_effect = pika.exceptions.AMQPConnectionError()
    consumer = Consumer("amqp://guest:guest@127.0.0.1:5672/%2F", collection)
    try:
        consumer.process(broker, SimpleNamespace(delivery_tag=7), pika.BasicProperties(), b"invalid")
    except pika.exceptions.AMQPConnectionError:
        pass
    broker.basic_ack.assert_not_called()


def test_only_owner_can_mark_notification_read():
    notification = ObjectId()
    collection = Mock()
    collection.find_one_and_update.return_value = {
        "_id": notification, "user_id": str(OWNER), "event_id": str(uuid4()), "is_read": True,
    }
    app.state.collection = collection
    app.dependency_overrides[actor] = lambda: {"id": OWNER, "role": "MEMBER"}
    client = TestClient(app)
    try:
        response = client.patch(f"/api/v1/notifications/{notification}/read")
        assert response.status_code == 200
        assert response.json()["data"]["is_read"]
        assert collection.find_one_and_update.call_args.args[0]["user_id"] == str(OWNER)
        collection.find_one_and_update.return_value = None
        collection.find_one.return_value = None
        assert client.patch(f"/api/v1/notifications/{ObjectId()}/read").status_code == 404
    finally:
        app.dependency_overrides.clear()
