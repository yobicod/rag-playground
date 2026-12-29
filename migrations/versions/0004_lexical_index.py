"""Store full-text vectors alongside their canonical chunks."""

from alembic import op

revision = "0004"
down_revision = "0003"


def upgrade():
    op.execute("ALTER TABLE document_chunks ADD COLUMN search_vector tsvector")
    op.execute("CREATE INDEX document_chunks_search_gin ON document_chunks USING gin (search_vector)")


def downgrade():
    op.execute("ALTER TABLE document_chunks DROP COLUMN search_vector")
