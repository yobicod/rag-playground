"""Create tenant-qualified document and job tables."""

from alembic import op

revision = "0001"
down_revision = None

TABLES = {
    "tenants": """
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        name text NOT NULL UNIQUE
    """,
    "users": """
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        tenant_id uuid NOT NULL REFERENCES tenants(id),
        email text NOT NULL UNIQUE,
        password_hash text NOT NULL,
        role text NOT NULL DEFAULT 'user' CHECK (role IN ('user', 'admin')),
        active boolean NOT NULL DEFAULT true,
        UNIQUE (tenant_id, id)
    """,
    "groups": """
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        tenant_id uuid NOT NULL REFERENCES tenants(id),
        name text NOT NULL,
        UNIQUE (tenant_id, id),
        UNIQUE (tenant_id, name)
    """,
    "group_members": """
        tenant_id uuid NOT NULL,
        group_id uuid NOT NULL,
        user_id uuid NOT NULL,
        PRIMARY KEY (tenant_id, group_id, user_id),
        FOREIGN KEY (tenant_id, group_id) REFERENCES groups(tenant_id, id) ON DELETE CASCADE,
        FOREIGN KEY (tenant_id, user_id) REFERENCES users(tenant_id, id) ON DELETE CASCADE
    """,
    "sessions": """
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        expires_at timestamptz NOT NULL
    """,
    "documents": """
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        tenant_id uuid NOT NULL,
        owner_id uuid,
        filename text,
        mime text,
        storage_key text,
        status text NOT NULL DEFAULT 'PENDING'
            CHECK (status IN ('PENDING','PROCESSING','READY','FAILED','DELETED')),
        version integer NOT NULL DEFAULT 1 CHECK (version > 0),
        created_at timestamptz NOT NULL DEFAULT now(),
        deleted_at timestamptz,
        cleanup_status text CHECK (cleanup_status IN ('PENDING','PROCESSING','COMPLETE','FAILED')),
        cleanup_completed_at timestamptz,
        error_code text,
        external_processing_allowed boolean NOT NULL DEFAULT false,
        UNIQUE (tenant_id, id),
        FOREIGN KEY (tenant_id, owner_id) REFERENCES users(tenant_id, id),
        CHECK (status = 'DELETED' OR (owner_id IS NOT NULL AND filename IS NOT NULL
            AND mime IS NOT NULL AND storage_key IS NOT NULL))
    """,
    "document_user_grants": """
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        tenant_id uuid NOT NULL,
        document_id uuid NOT NULL,
        user_id uuid NOT NULL,
        UNIQUE (tenant_id, document_id, user_id),
        FOREIGN KEY (tenant_id, document_id) REFERENCES documents(tenant_id, id),
        FOREIGN KEY (tenant_id, user_id) REFERENCES users(tenant_id, id)
    """,
    "document_group_grants": """
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        tenant_id uuid NOT NULL,
        document_id uuid NOT NULL,
        group_id uuid NOT NULL,
        UNIQUE (tenant_id, document_id, group_id),
        FOREIGN KEY (tenant_id, document_id) REFERENCES documents(tenant_id, id),
        FOREIGN KEY (tenant_id, group_id) REFERENCES groups(tenant_id, id)
    """,
    "embedding_indexes": """
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        model_id text NOT NULL,
        dimension integer NOT NULL CHECK (dimension > 0),
        distance_metric text NOT NULL CHECK (distance_metric = 'cosine'),
        collection_name text NOT NULL UNIQUE,
        status text NOT NULL CHECK (status IN ('STAGING','ACTIVE','RETIRED'))
    """,
    "document_chunks": """
        id uuid PRIMARY KEY,
        document_id uuid NOT NULL REFERENCES documents(id),
        version integer NOT NULL CHECK (version > 0),
        ordinal integer NOT NULL CHECK (ordinal >= 0),
        type text NOT NULL CHECK (type IN ('text','table','image')),
        page integer CHECK (page > 0),
        section text,
        source_ref jsonb NOT NULL,
        content text NOT NULL,
        artifact_key text,
        structured_table_json jsonb,
        extraction_method text NOT NULL,
        uncertainty boolean NOT NULL DEFAULT false,
        extraction_model text,
        embedding_index_id uuid NOT NULL REFERENCES embedding_indexes(id),
        UNIQUE (document_id, version, ordinal)
    """,
    "outbox_events": """
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        event_type text NOT NULL CHECK (event_type IN ('ingest','cleanup')),
        document_id uuid NOT NULL REFERENCES documents(id),
        version integer NOT NULL CHECK (version > 0),
        status text NOT NULL DEFAULT 'PENDING'
            CHECK (status IN ('PENDING','PROCESSING','COMPLETE','FAILED')),
        attempts integer NOT NULL DEFAULT 0 CHECK (attempts >= 0),
        next_attempt_at timestamptz NOT NULL DEFAULT now(),
        created_at timestamptz NOT NULL DEFAULT now(),
        lease_expires_at timestamptz,
        lease_token uuid,
        UNIQUE (event_type, document_id, version)
    """,
    "audit_events": """
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        actor_id uuid,
        tenant_id uuid NOT NULL REFERENCES tenants(id),
        action text NOT NULL,
        document_id uuid NOT NULL,
        timestamp timestamptz NOT NULL DEFAULT now(),
        outcome text NOT NULL,
        FOREIGN KEY (tenant_id, actor_id) REFERENCES users(tenant_id, id),
        FOREIGN KEY (tenant_id, document_id) REFERENCES documents(tenant_id, id)
    """,
}

INDEXES = (
    "CREATE INDEX ON documents (tenant_id, status, created_at DESC, id)",
    "CREATE INDEX ON documents (tenant_id, owner_id)",
    "CREATE INDEX ON group_members (tenant_id, user_id, group_id)",
    "CREATE INDEX ON document_user_grants (tenant_id, user_id, document_id)",
    "CREATE INDEX ON document_group_grants (tenant_id, group_id, document_id)",
    "CREATE INDEX ON sessions (expires_at)",
    "CREATE INDEX ON audit_events (tenant_id, document_id, timestamp DESC)",
    "CREATE INDEX ON outbox_events (status, next_attempt_at, lease_expires_at)",
    "CREATE UNIQUE INDEX embedding_indexes_one_active ON embedding_indexes (status) WHERE status = 'ACTIVE'",
)


def upgrade():
    for table, columns in TABLES.items():
        op.execute(f"CREATE TABLE {table} ({columns})")
    for index in INDEXES:
        op.execute(index)


def downgrade():
    for table in reversed(TABLES):
        op.drop_table(table)
