import logging
from time import time
from typing import Literal
from uuid import UUID

import pika
from pydantic import AwareDatetime, BaseModel, Field, ValidationError
from prometheus_client import Counter
from pymongo.errors import DuplicateKeyError, PyMongoError

from .api import DEPENDENCIES, REGISTRY, log

EXCHANGE = "libraflow.events"
QUEUE = "notification.loan-events"
RETRY = QUEUE + ".retry"
DEAD = QUEUE + ".dlq"
MAX_RETRIES = 3
RETRY_DELAY_SECONDS = 5
PROCESSED = Counter("libraflow_notifications_processed", "Events processed", ("result",), registry=REGISTRY)
FAILED = Counter("libraflow_notification_failures", "Event processing failures", ("reason",), registry=REGISTRY)
TYPE_TEXT = {
    "loan.created": ("BOOK_BORROWED", "Book borrowed", "You borrowed {book}. Your loan is due on {date}."),
    "loan.returned": ("BOOK_RETURNED", "Book returned", "Your return of {book} has been recorded."),
    "loan.overdue": ("LOAN_OVERDUE", "Book overdue", "{book} was due on {date}. Please return it to the library."),
}


class EventData(BaseModel):
    loan_id: UUID
    user_id: UUID
    book_id: str = Field(pattern=r"^[a-fA-F0-9]{24}$")
    book_title: str = Field(min_length=1, max_length=200)
    borrowed_at: AwareDatetime
    due_at: AwareDatetime
    returned_at: AwareDatetime | None = None


class Event(BaseModel):
    event_id: UUID
    event_type: Literal["loan.created", "loan.returned", "loan.overdue"]
    event_version: Literal[1]
    occurred_at: AwareDatetime
    source: Literal["loan-service"]
    correlation_id: UUID
    data: EventData


def persist(collection, event):
    kind, title, template = TYPE_TEXT[event.event_type]
    data = event.data
    try:
        result = collection.update_one({"event_id": str(event.event_id)}, {"$setOnInsert": {
            "event_id": str(event.event_id), "loan_id": str(data.loan_id), "user_id": str(data.user_id),
            "type": kind, "title": title, "message": template.format(book=data.book_title, date=data.due_at.date().isoformat()),
            "is_read": False, "created_at": event.occurred_at, "read_at": None,
        }}, upsert=True)
    except DuplicateKeyError:
        return False
    return result.upserted_id is not None


class Consumer:
    def __init__(self, url, collection):
        self.parameters = pika.URLParameters(url)
        self.parameters.connection_attempts = 1
        self.parameters.socket_timeout = 2
        self.parameters.stack_timeout = 4
        self.parameters.blocked_connection_timeout = 3
        self.parameters.heartbeat = 10
        self.collection = collection
        self.ready = False

    def configure(self, channel):
        channel.exchange_declare(EXCHANGE, exchange_type="topic", durable=True)
        channel.queue_declare(QUEUE, durable=True)
        channel.queue_declare(RETRY, durable=True)
        channel.queue_declare(DEAD, durable=True)
        for routing in TYPE_TEXT:
            channel.queue_bind(QUEUE, EXCHANGE, routing)
        channel.basic_qos(prefetch_count=4)
        channel.confirm_delivery()

    @staticmethod
    def republish(channel, queue, body, original, event, headers):
        channel.basic_publish(
            "", queue, body,
            properties=pika.BasicProperties(
                content_type="application/json", delivery_mode=2, headers=headers,
                message_id=str(event.event_id) if event else original.message_id,
                correlation_id=str(event.correlation_id) if event else None,
                type=event.event_type if event else None, timestamp=int(time()),
            ),
            mandatory=True,
        )

    def process(self, channel, method, properties, body):
        try:
            if len(body) > 65536:
                raise ValueError("event too large")
            event = Event.model_validate_json(body)
            if event.event_type == "loan.returned" and event.data.returned_at is None:
                raise ValueError("return timestamp missing")
        except (ValidationError, ValueError):
            FAILED.labels("invalid").inc()
            self.republish(channel, DEAD, body, properties, None, {"failure_reason": "invalid_event"})
        else:
            try:
                created = persist(self.collection, event)
                PROCESSED.labels("created" if created else "duplicate").inc()
                log("loan event processed", correlation_id=str(event.correlation_id), event_type=event.event_type)
            except PyMongoError as error:
                DEPENDENCIES.labels("database").inc()
                FAILED.labels("storage").inc()
                attempt = (properties.headers or {}).get("libraflow-attempt", 0)
                if type(attempt) is not int or not 0 <= attempt <= MAX_RETRIES:
                    attempt = MAX_RETRIES
                queue = RETRY if attempt < MAX_RETRIES else DEAD
                self.republish(channel, queue, body, properties, event, {
                    "libraflow-attempt": attempt + 1, "failure_reason": "storage_error",
                })
                log("notification processing deferred", logging.WARNING, correlation_id=str(event.correlation_id),
                    attempt=attempt + 1, error_type=type(error).__name__)
        channel.basic_ack(method.delivery_tag)

    def run(self, stop):
        while not stop.is_set():
            try:
                with pika.BlockingConnection(self.parameters) as connection:
                    channel = connection.channel()
                    self.configure(channel)
                    self.ready = True
                    retry = None
                    for method, properties, body in channel.consume(QUEUE, inactivity_timeout=1):
                        if stop.is_set():
                            return
                        if method:
                            self.process(channel, method, properties, body)
                        # Keep one retry unacknowledged until it is due, so disconnects
                        # put it back on the durable queue.
                        if retry is None:
                            retry_message = channel.basic_get(RETRY, auto_ack=False)
                            if retry_message[0] is not None:
                                retry = retry_message
                        if retry and time() >= (retry[1].timestamp or 0) + RETRY_DELAY_SECONDS:
                            self.process(channel, *retry)
                            retry = None
            except (pika.exceptions.AMQPError, OSError) as error:
                DEPENDENCIES.labels("rabbitmq").inc()
                log("notification consumer will reconnect", logging.WARNING, error_type=type(error).__name__)
            finally:
                self.ready = False
            stop.wait(5)
