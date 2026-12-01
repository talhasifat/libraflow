from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, Index, String, UniqueConstraint, create_engine, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID as PgUuid
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


def now():
    return datetime.now(timezone.utc)


def create_sessions(url):
    engine = create_engine(
        url, pool_size=5, max_overflow=2, pool_timeout=3, pool_pre_ping=True,
        connect_args={"connect_timeout": 3, "options": "-c statement_timeout=5000 -c lock_timeout=4000"},
    )
    return engine, sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class Loan(Base):
    __tablename__ = "loans"
    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key", name="uq_loan_user_key"),
        CheckConstraint("status IN ('PENDING','ACTIVE','RETURN_PENDING','RETURNED','FAILED')", name="ck_loan_status"),
        Index("ix_loan_user_created", "user_id", "created_at"),
        Index("ix_loan_status_due", "status", "due_at"),
        Index("ix_loan_status_updated", "status", "updated_at"),
        Index("ix_loan_created", "created_at"),
        Index("ix_loan_book", "book_id"),
        Index("uq_loan_open_member_book", "user_id", "book_id", unique=True,
              postgresql_where=text("status IN ('PENDING','ACTIVE','RETURN_PENDING')")),
    )

    id: Mapped[UUID] = mapped_column(PgUuid(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(PgUuid(as_uuid=True))
    book_id: Mapped[str] = mapped_column(String(24))
    book_title: Mapped[str] = mapped_column(String(200), default="", server_default="")
    status: Mapped[str] = mapped_column(String(14))
    borrowed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    returned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    idempotency_key: Mapped[str] = mapped_column(String(128))
    error_code: Mapped[str | None] = mapped_column(String(50))
    correlation_id: Mapped[UUID] = mapped_column(PgUuid(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now, server_default=func.now())


class OutboxEvent(Base):
    __tablename__ = "outbox_events"
    __table_args__ = (
        UniqueConstraint("aggregate_id", "event_type", name="uq_outbox_aggregate_type"),
        Index("ix_outbox_pending", "next_attempt_at", "created_at", postgresql_where=text("published_at IS NULL")),
    )

    id: Mapped[UUID] = mapped_column(PgUuid(as_uuid=True), primary_key=True, default=uuid4)
    event_type: Mapped[str] = mapped_column(String(40))
    aggregate_id: Mapped[UUID] = mapped_column(PgUuid(as_uuid=True))
    payload: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, server_default=func.now())
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(default=0, server_default="0")
    last_error: Mapped[str | None] = mapped_column(String(100))
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, server_default=func.now())
