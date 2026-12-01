import os
from contextlib import contextmanager
from datetime import timedelta
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import httpx
import pika
import pytest
from sqlalchemy import select

from app.api import ApiError
from app.database import Base, Loan, OutboxEvent, create_sessions, now
from app.dependencies import Clients
from app.messaging import Publisher
from app.workflows import Workflows, view

BOOK = "ab" * 12


def test_dependency_timeout_is_reported_without_assuming_reservation_failure():
    clients = Clients("http://user.test", "http://book.test", "test", 1)
    clients.http.close()
    clients.http = httpx.Client(transport=httpx.MockTransport(
        lambda request: (_ for _ in ()).throw(httpx.ReadTimeout("timeout", request=request))
    ))
    try:
        with pytest.raises(ApiError) as failure:
            clients.reserve(SimpleNamespace(book_id=BOOK, id=uuid4(), correlation_id=uuid4()))
        assert failure.value.status == 503
    finally:
        clients.close()


def test_due_date_is_derived_and_unowned_loan_is_hidden():
    loan = Loan(user_id=uuid4(), status="ACTIVE", due_at=now() - timedelta(seconds=1))
    assert view(loan)["overdue"]
    with pytest.raises(ApiError) as failure:
        Workflows.check_access(loan, {"id": uuid4(), "role": "MEMBER"})
    assert failure.value.status == 404
    Workflows.check_access(loan, {"id": uuid4(), "role": "LIBRARIAN"})
    loan.status = "RETURNED"
    assert not view(loan)["overdue"]


def test_activation_and_return_add_outbox_objects_inside_transactions():
    loan = Loan(id=uuid4(), user_id=uuid4(), book_id=BOOK, status="PENDING", correlation_id=uuid4())
    added = []
    db = Mock()
    db.scalar.return_value = loan
    db.add.side_effect = added.append

    @contextmanager
    def begin():
        yield db

    sessions = Mock()
    sessions.begin.side_effect = begin
    clients = Mock()
    clients.reserve.side_effect = [ApiError(503, "DEPENDENCY_UNAVAILABLE", "Timeout"), SimpleNamespace(book_title="Atlas")]
    work = Workflows(sessions, clients, 3, 14)
    assert work.advance(loan.id).status == "PENDING"
    assert not added
    assert work.advance(loan.id).status == "ACTIVE"
    assert added[0].payload["event_type"] == "loan.created"
    assert loan.due_at == loan.borrowed_at + timedelta(days=14)
    returned, status = work.return_book(loan.id, {"id": loan.user_id, "role": "MEMBER"}, str(uuid4()))
    assert (returned.status, status) == ("RETURNED", 200)
    assert added[1].payload["data"]["returned_at"]
    assert [item.event_type for item in added] == ["loan.created", "loan.returned"]


def test_outbox_failure_keeps_event_and_allows_confirmed_retry():
    event = OutboxEvent(id=uuid4(), event_type="loan.created", attempts=0, payload={"correlation_id": str(uuid4())})
    sessions = Mock()
    sessions.return_value.__enter__ = Mock(return_value=Mock(**{"scalar.return_value": 1}))
    sessions.return_value.__exit__ = Mock(return_value=False)
    db = Mock()
    db.scalar.side_effect = [event, event, None]

    @contextmanager
    def begin():
        yield db

    sessions.begin.side_effect = begin
    publisher = Publisher("amqp://guest:guest@127.0.0.1:5672/%2F", sessions)
    publisher.publish = Mock(side_effect=[pika.exceptions.AMQPConnectionError(), None])
    publisher.flush(Event())
    assert not event.published_at
    assert event.next_attempt_at > now()
    publisher.flush(Event())
    assert event.published_at
    assert event.attempts == 2
    assert event.last_error is None


@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="set TEST_DATABASE_URL to a dedicated PostgreSQL test database")
def test_postgres_borrow_recovery_idempotency_limit_and_transaction():
    engine, sessions = create_sessions(os.environ["TEST_DATABASE_URL"])
    Base.metadata.create_all(engine)
    user = {"id": uuid4(), "role": "MEMBER"}
    correlation = str(uuid4())
    clients = Mock()
    clients.reserve.side_effect = [
        ApiError(503, "DEPENDENCY_UNAVAILABLE", "Timeout"),
        SimpleNamespace(book_title="Atlas"),
        ApiError(409, "BOOK_UNAVAILABLE", "No copies available"),
    ]
    service = Workflows(sessions, clients, 1, 14)
    try:
        pending, status = service.borrow(user, BOOK, "borrow-1", correlation)
        assert (pending.status, status) == ("PENDING", 202)
        with sessions.begin() as db:
            db.get(Loan, pending.id).updated_at = now() - timedelta(seconds=10)
        service.reconcile()
        active, status = service.borrow(user, BOOK, "borrow-1", correlation)
        assert (active.id, active.status, status) == (pending.id, "ACTIVE", 200)
        for other, code in ((BOOK, "DUPLICATE_LOAN"), ("ba" * 12, "LOAN_LIMIT")):
            with pytest.raises(ApiError) as failure:
                service.borrow(user, other, "unrelated-key", correlation)
            assert failure.value.code == code
        with pytest.raises(ApiError):
            service.return_book(active.id, {"id": uuid4(), "role": "MEMBER"}, correlation)
        assert service.return_book(active.id, user, correlation)[0].status == "RETURNED"
        with pytest.raises(ApiError) as failure:
            service.borrow(user, "ba" * 12, "unavailable", correlation)
        assert failure.value.code == "BOOK_UNAVAILABLE"
        with sessions() as db:
            assert set(db.scalars(select(OutboxEvent.event_type).where(OutboxEvent.aggregate_id == active.id))) == {
                "loan.created", "loan.returned",
            }
            assert db.scalar(select(Loan.status).where(Loan.user_id == user["id"], Loan.idempotency_key == "unavailable")) == "FAILED"
    finally:
        engine.dispose()
