"""Track broker publication separately from worker retry eligibility."""

from alembic import op

revision = "0003"
down_revision = "0002"


def upgrade():
    op.execute("""
        ALTER TABLE outbox_events ADD COLUMN dispatch_after timestamptz NOT NULL DEFAULT now()
    """)


def downgrade():
    op.execute("ALTER TABLE outbox_events DROP COLUMN dispatch_after")
