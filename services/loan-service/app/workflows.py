from datetime import timedelta
from uuid import UUID, uuid4

from prometheus_client import Counter
from sqlalchemy import func, select, text

from .api import ApiError, REGISTRY
from .database import Loan, OutboxEvent, now

OPEN = ("PENDING", "ACTIVE", "RETURN_PENDING")
PENDING = ("PENDING", "RETURN_PENDING")
CREATED = Counter("libraflow_loans_created", "Loans activated", registry=REGISTRY)
RETURNED = Counter("libraflow_loans_returned", "Loans returned", registry=REGISTRY)


def view(loan):
    result = {name: getattr(loan, name) for name in (
        "id", "user_id", "book_id", "book_title", "status", "borrowed_at", "due_at", "returned_at", "created_at", "updated_at",
    )}
    result["overdue"] = loan.status == "ACTIVE" and loan.due_at is not None and loan.due_at < now()
    return result


def enqueue(db, loan, event_type):
    event_id = uuid4()
    timestamp = now()
    data = {
        "loan_id": str(loan.id), "user_id": str(loan.user_id), "book_id": loan.book_id,
        "book_title": loan.book_title,
        "borrowed_at": loan.borrowed_at.isoformat(),
        "due_at": loan.due_at.isoformat(),
    }
    if loan.returned_at:
        data["returned_at"] = loan.returned_at.isoformat()
    db.add(OutboxEvent(id=event_id, event_type=event_type, aggregate_id=loan.id, payload={
        "event_id": str(event_id), "event_type": event_type, "event_version": 1,
        "occurred_at": timestamp.isoformat(), "source": "loan-service",
        "correlation_id": str(loan.correlation_id), "data": data,
    }))


class Workflows:
    def __init__(self, sessions, clients, active_limit, duration):
        self.sessions = sessions
        self.clients = clients
        self.active_limit = active_limit
        self.duration = duration

    def borrow(self, user, book_id, key, correlation):
        if user["role"] != "MEMBER":
            raise ApiError(403, "FORBIDDEN", "Only members can borrow books.")
        user_id = user["id"]
        with self.sessions() as db:
            existing = db.scalar(select(Loan).where(Loan.user_id == user_id, Loan.idempotency_key == key))
        if existing:
            self.match_book(existing, book_id)
            return self.borrow_result(self.advance(existing.id), created=False)

        self.clients.member(user_id, correlation)
        with self.sessions.begin() as db:
            # Stable 64-bit advisory key. A hash collision only serializes two unrelated members.
            db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:user_id, 0))"),
                       {"user_id": str(user_id)})
            loan = db.scalar(select(Loan).where(Loan.user_id == user_id, Loan.idempotency_key == key))
            created = loan is None
            if loan:
                self.match_book(loan, book_id)
            else:
                open_loans = Loan.user_id == user_id, Loan.status.in_(OPEN)
                if db.scalar(select(Loan.id).where(*open_loans, Loan.book_id == book_id)):
                    raise ApiError(409, "DUPLICATE_LOAN", "You already have an open loan for this book.")
                if db.scalar(select(func.count()).select_from(Loan).where(*open_loans)) >= self.active_limit:
                    raise ApiError(409, "LOAN_LIMIT", f"You can have up to {self.active_limit} open loans.")
                loan = Loan(user_id=user_id, book_id=book_id, idempotency_key=key,
                            status="PENDING", correlation_id=UUID(str(correlation)))
                db.add(loan)
                db.flush()

        return self.borrow_result(self.advance(loan.id), created)

    @staticmethod
    def match_book(loan, book_id):
        if loan.book_id != book_id:
            raise ApiError(409, "IDEMPOTENCY_CONFLICT", "This request key belongs to a different book.")

    @staticmethod
    def borrow_result(loan, created):
        if loan.status == "FAILED":
            if loan.error_code == "BOOK_NOT_FOUND":
                raise ApiError(404, "BOOK_NOT_FOUND", "Book not found.")
            raise ApiError(409, "BOOK_UNAVAILABLE", "No copies are currently available.")
        return loan, 202 if loan.status == "PENDING" else (201 if created else 200)

    def return_book(self, loan_id, user, correlation):
        with self.sessions.begin() as db:
            loan = self.lock(db, loan_id)
            self.check_access(loan, user)
            if loan.status == "ACTIVE":
                loan.status = "RETURN_PENDING"
                loan.correlation_id = UUID(str(correlation))
            elif loan.status not in ("RETURN_PENDING", "RETURNED"):
                raise ApiError(409, "INVALID_LOAN_STATE", "This loan is not ready to return.")
        loan = self.advance(loan_id)
        return loan, 202 if loan.status == "RETURN_PENDING" else 200

    @staticmethod
    def lock(db, loan_id):
        return db.scalar(select(Loan).where(Loan.id == loan_id).with_for_update())

    @staticmethod
    def check_access(loan, user):
        if not loan or (user["role"] != "LIBRARIAN" and loan.user_id != user["id"]):
            raise ApiError(404, "LOAN_NOT_FOUND", "Loan not found.")

    def advance(self, loan_id):
        event = None
        with self.sessions.begin() as db:
            loan = self.lock(db, loan_id)
            if not loan:
                raise ApiError(404, "LOAN_NOT_FOUND", "Loan not found.")

            try:
                # Hold the row lock through the bounded call so each state has one worker at a time.
                if loan.status == "PENDING":
                    stock = self.clients.reserve(loan)
                    loan.book_title = stock.book_title
                    loan.borrowed_at = now()
                    loan.due_at = loan.borrowed_at + timedelta(days=self.duration)
                    loan.status = "ACTIVE"
                    enqueue(db, loan, "loan.created")
                    event = CREATED
                elif loan.status == "RETURN_PENDING":
                    self.clients.release(loan)
                    loan.returned_at = now()
                    loan.status = "RETURNED"
                    enqueue(db, loan, "loan.returned")
                    event = RETURNED
            except ApiError as error:
                if loan.status == "PENDING" and error.code in ("BOOK_NOT_FOUND", "BOOK_UNAVAILABLE"):
                    loan.status = "FAILED"
                    loan.error_code = error.code
                elif error.status == 503:
                    # A timeout can follow a completed reservation. Leave the state recoverable.
                    loan.updated_at = now()
                else:
                    raise
        if event:
            event.inc()
        return loan

    def reconcile(self):
        with self.sessions() as db:
            ids = list(db.scalars(
                select(Loan.id).where(Loan.status.in_(PENDING), Loan.updated_at < now() - timedelta(seconds=4))
                .order_by(Loan.updated_at).limit(5)
            ))
        for loan_id in ids:
            self.advance(loan_id)

    def overdue(self):
        already_queued = select(OutboxEvent.id).where(
            OutboxEvent.aggregate_id == Loan.id, OutboxEvent.event_type == "loan.overdue",
        ).exists()
        with self.sessions.begin() as db:
            loans = db.scalars(select(Loan).where(
                Loan.status == "ACTIVE", Loan.due_at < now(), ~already_queued,
            ).order_by(Loan.due_at).limit(50).with_for_update(skip_locked=True))
            for loan in loans:
                # A concurrent scanner may have committed after this query's snapshot was taken.
                exists = db.scalar(select(OutboxEvent.id).where(OutboxEvent.aggregate_id == loan.id, OutboxEvent.event_type == "loan.overdue"))
                if not exists:
                    enqueue(db, loan, "loan.overdue")
