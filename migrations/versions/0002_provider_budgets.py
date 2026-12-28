"""Track conservative daily inference reservations."""

from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade():
    op.execute("""
        CREATE TABLE provider_budget (
            day date NOT NULL,
            lane text NOT NULL CHECK (lane IN ('query','ingestion')),
            reserved_microusd bigint NOT NULL CHECK (reserved_microusd >= 0),
            PRIMARY KEY (day, lane)
        )
    """)


def downgrade():
    op.drop_table("provider_budget")
