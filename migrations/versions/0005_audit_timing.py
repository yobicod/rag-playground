"""Record document job durations for tenant operational reporting."""

from alembic import op

revision = "0005"
down_revision = "0004"


def upgrade():
    op.execute("ALTER TABLE audit_events ADD COLUMN duration_ms integer CHECK (duration_ms >= 0)")
    op.execute("CREATE INDEX audit_events_tenant_time ON audit_events (tenant_id, timestamp DESC, id DESC)")


def downgrade():
    op.execute("DROP INDEX audit_events_tenant_time")
    op.execute("ALTER TABLE audit_events DROP COLUMN duration_ms")
