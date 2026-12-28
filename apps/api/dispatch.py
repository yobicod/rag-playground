"""Publish durable PostgreSQL work to the disposable broker."""

import asyncio
import logging

from qdrant_client import AsyncQdrantClient
from sqlalchemy import text

from .config import Settings
from .database import connect
from .reconcile import Reconcile
from .storage import storage
from .worker import process_document

log = logging.getLogger(__name__)


async def tick(engine):
    async with engine.begin() as conn:
        # Retire superseded deliveries. Terminal documents never depend on old ingest events.
        await conn.execute(text("""
            UPDATE outbox_events e SET status='COMPLETE', lease_token=NULL, lease_expires_at=NULL
            FROM documents d WHERE e.document_id=d.id AND e.version<>d.version
            AND e.status IN ('PENDING','PROCESSING')
        """))
        await conn.execute(text("""
            WITH exhausted AS (
                UPDATE outbox_events SET status='FAILED', lease_token=NULL
                WHERE status='PROCESSING' AND lease_expires_at < now() AND attempts >= 6
                RETURNING document_id, version, event_type
            )
            UPDATE documents d SET
                status=CASE WHEN e.event_type='ingest' THEN 'FAILED' ELSE d.status END,
                error_code=CASE WHEN e.event_type='ingest' THEN 'WORKER_LOST' ELSE d.error_code END,
                cleanup_status=CASE WHEN e.event_type='cleanup' THEN 'FAILED' ELSE d.cleanup_status END
            FROM exhausted e WHERE d.id=e.document_id AND d.version=e.version
        """))
        rows = (await conn.execute(text("""
            WITH due AS (
                SELECT id FROM outbox_events WHERE attempts < 6 AND next_attempt_at <= now() AND dispatch_after <= now()
                AND (status='PENDING' OR (status='PROCESSING' AND lease_expires_at < now()))
                ORDER BY (event_type='cleanup') DESC, next_attempt_at
                LIMIT 10 FOR UPDATE SKIP LOCKED
            )
            UPDATE outbox_events e SET dispatch_after=now()+interval '10 seconds'
            FROM due WHERE e.id=due.id RETURNING e.id, e.document_id, e.version, e.event_type
        """))).mappings().all()
        await conn.execute(text("DELETE FROM sessions WHERE expires_at <= now()"))
    for row in sorted(rows, key=lambda entry: entry["event_type"] != "cleanup"):
        await asyncio.to_thread(
            process_document.apply_async,
            args=(str(row["id"]), str(row["document_id"]), row["version"]),
            expires=30, retry=False,
        )


async def main():
    settings = Settings()
    engine = connect(settings.database_url.get_secret_value())
    vectors = AsyncQdrantClient(url=settings.qdrant_url, timeout=8)
    reconciliation = Reconcile(engine, storage(settings), vectors, settings.minio_bucket)

    async def sweep():
        while True:
            try:
                await reconciliation.documents()
                await reconciliation.orphans()
            except Exception:
                log.warning("Content reconciliation deferred")
            await asyncio.sleep(30)
    sweeper = asyncio.create_task(sweep())
    try:
        while True:
            try:
                await tick(engine)
            except Exception:
                log.warning("Dispatch failed; durable work remains pending")
            await asyncio.sleep(2)
    finally:
        sweeper.cancel()
        await asyncio.gather(sweeper, return_exceptions=True)
        await vectors.close()
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
