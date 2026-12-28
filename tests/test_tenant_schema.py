"""Run against a migrated disposable PostgreSQL database via DATABASE_URL."""

import os

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from apps.api.database import connect


@pytest.mark.asyncio
@pytest.mark.skipif(not os.getenv("DATABASE_URL"), reason="requires migrated PostgreSQL")
async def test_tenant_constraints():
    engine = connect(os.environ["DATABASE_URL"])
    try:
        async with engine.connect() as conn:
            transaction = await conn.begin()
            try:
                tenants = (await conn.scalars(text("""
                    INSERT INTO tenants (name)
                    VALUES (gen_random_uuid()::text), (gen_random_uuid()::text)
                    RETURNING id
                """))).all()
                alice, bob = (await conn.scalars(text("""
                    INSERT INTO users (tenant_id, email, password_hash)
                    VALUES (:a, gen_random_uuid()::text, 'fixture'),
                           (:b, gen_random_uuid()::text, 'fixture') RETURNING id
                """), {"a": tenants[0], "b": tenants[1]})).all()
                group = await conn.scalar(text("""
                    INSERT INTO groups (tenant_id, name) VALUES (:a, 'Claims') RETURNING id
                """), {"a": tenants[0]})
                doc = await conn.scalar(text("""
                    INSERT INTO documents (tenant_id, owner_id, filename, mime, storage_key)
                    VALUES (:a, :alice, 'policy.pdf', 'application/pdf', 'opaque') RETURNING id
                """), {"a": tenants[0], "alice": alice})
                for statement in (
                    "INSERT INTO group_members (tenant_id, group_id, user_id) VALUES (:a, :g, :bob)",
                    "INSERT INTO document_user_grants (tenant_id, document_id, user_id) VALUES (:a, :d, :bob)",
                    "INSERT INTO document_group_grants (tenant_id, document_id, group_id) VALUES (:b, :d, :g)",
                ):
                    with pytest.raises(IntegrityError):
                        async with conn.begin_nested():
                            await conn.execute(text(statement), {
                                "a": tenants[0], "b": tenants[1], "g": group, "bob": bob, "d": doc,
                            })
            finally:
                await transaction.rollback()
    finally:
        await engine.dispose()
