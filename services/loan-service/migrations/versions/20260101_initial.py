"""Create loans and transactional outbox."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20260101_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "loans",
        sa.Column("id", postgresql.UUID(), primary_key=True),
        sa.Column("user_id", postgresql.UUID(), nullable=False),
        sa.Column("book_id", sa.String(24), nullable=False),
        sa.Column("book_title", sa.String(200), nullable=False, server_default=""),
        sa.Column("status", sa.String(14), nullable=False),
        sa.Column("borrowed_at", sa.DateTime(timezone=True)),
        sa.Column("due_at", sa.DateTime(timezone=True)),
        sa.Column("returned_at", sa.DateTime(timezone=True)),
        sa.Column("idempotency_key", sa.String(128), nullable=False),
        sa.Column("error_code", sa.String(50)),
        sa.Column("correlation_id", postgresql.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("user_id", "idempotency_key", name="uq_loan_user_key"),
        sa.CheckConstraint("status IN ('PENDING','ACTIVE','RETURN_PENDING','RETURNED','FAILED')", name="ck_loan_status"),
    )
    op.create_index("ix_loan_user_created", "loans", ["user_id", "created_at"])
    op.create_index("ix_loan_status_due", "loans", ["status", "due_at"])
    op.create_index("ix_loan_status_updated", "loans", ["status", "updated_at"])
    op.create_index("ix_loan_created", "loans", ["created_at"])
    op.create_index("ix_loan_book", "loans", ["book_id"])
    op.create_index("uq_loan_open_member_book", "loans", ["user_id", "book_id"], unique=True,
                    postgresql_where=sa.text("status IN ('PENDING','ACTIVE','RETURN_PENDING')"))
    op.create_table(
        "outbox_events",
        sa.Column("id", postgresql.UUID(), primary_key=True),
        sa.Column("event_type", sa.String(40), nullable=False),
        sa.Column("aggregate_id", postgresql.UUID(), nullable=False),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_error", sa.String(100)),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("aggregate_id", "event_type", name="uq_outbox_aggregate_type"),
    )
    op.create_index("ix_outbox_pending", "outbox_events", ["next_attempt_at", "created_at"],
                    postgresql_where=sa.text("published_at IS NULL"))


def downgrade():
    op.drop_table("outbox_events")
    op.drop_table("loans")
