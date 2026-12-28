"""Sweep stale content independently of job delivery in a bounded round-robin."""

import asyncio
from datetime import datetime, timedelta, timezone
from uuid import UUID

from qdrant_client import models
from sqlalchemy import text

from .jobs import lock_key, selector


class Reconcile:
    def __init__(self, engine, objects, vectors, bucket, *, orphan_grace=timedelta(minutes=20)):
        self.engine, self.objects, self.vectors, self.bucket = engine, objects, vectors, bucket
        self.orphan_grace = orphan_grace
        self.document_cursor = None
        self.object_cursor = None

    async def documents(self):
        async with self.engine.connect() as conn:
            rows = (await conn.execute(text("""
                SELECT id, tenant_id, status, version, cleanup_status FROM documents
                WHERE (CAST(:after AS uuid) IS NULL OR id > :after)
                ORDER BY id LIMIT 24
            """), {"after": self.document_cursor})).mappings().all()
            collections = (await conn.scalars(text("SELECT collection_name FROM embedding_indexes"))).all()
        for row in rows:
            await self.document(row, collections)
            self.document_cursor = row["id"]
        if len(rows) < 24:
            self.document_cursor = None

    async def document(self, row, collections):
        doc_id, version = row["id"], row["version"]
        key = lock_key(doc_id)
        async with self.engine.connect() as conn:
            if not await conn.scalar(text("SELECT pg_try_advisory_lock(:key)"), {"key": key}):
                return
            await conn.rollback()
            try:
                async with conn.begin():
                    current = (await conn.execute(text("""
                        SELECT version, status, cleanup_status FROM documents WHERE id=:id
                    """), {"id": doc_id})).mappings().one()
                    if current["version"] != version or current["status"] != row["status"]:
                        return
                    if current["status"] != "DELETED":
                        await conn.execute(text("DELETE FROM document_chunks WHERE document_id=:id AND version < :v"),
                                           {"id": doc_id, "v": version})
                prefix = f"{row['tenant_id']}/{doc_id}/"
                if current["status"] != "DELETED" and version > 1:
                    stale = selector(doc_id)
                    stale.must.append(models.FieldCondition(key="version", range=models.Range(lt=version)))
                    for collection in collections:
                        if await self.vectors.collection_exists(collection):
                            await self.vectors.delete(collection, models.FilterSelector(filter=stale), wait=True)

                    def stale_files():
                        if not self.objects.bucket_exists(self.bucket):
                            return
                        for obj in self.objects.list_objects(self.bucket, prefix=prefix, recursive=True):
                            suffix = obj.object_name.removeprefix(prefix).split("/", 1)[0]
                            if suffix.startswith("v") and suffix[1:].isdigit() and int(suffix[1:]) < version:
                                self.objects.remove_object(self.bucket, obj.object_name)

                    await asyncio.to_thread(stale_files)
                if current["status"] == "DELETED" and current["cleanup_status"] in {"FAILED", "COMPLETE"}:
                    def has_objects():
                        return self.objects.bucket_exists(self.bucket) and next(
                            self.objects.list_objects(self.bucket, prefix=prefix, recursive=True), None
                        ) is not None

                    residue = current["cleanup_status"] == "FAILED" or await asyncio.to_thread(has_objects)
                    if not residue:
                        for collection in collections:
                            if await self.vectors.collection_exists(collection) and (
                                await self.vectors.count(collection, count_filter=selector(doc_id), exact=True)
                            ).count:
                                residue = True
                                break
                    async with conn.begin():
                        if not residue:
                            residue = bool(await conn.scalar(text("""
                                SELECT EXISTS(SELECT 1 FROM document_chunks WHERE document_id=:id)
                            """), {"id": doc_id}))
                        if residue:
                            await conn.execute(text("""
                                UPDATE outbox_events SET status='PENDING', attempts=0, next_attempt_at=now(), dispatch_after=now()
                                WHERE document_id=:id AND version=:v AND event_type='cleanup'
                                AND status IN ('FAILED','COMPLETE')
                            """), {"id": doc_id, "v": version})
                            await conn.execute(text("""
                                UPDATE documents SET cleanup_status='PENDING', cleanup_completed_at=NULL
                                WHERE id=:id AND version=:v
                            """), {"id": doc_id, "v": version})
            finally:
                try:
                    await conn.rollback()
                    await conn.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": key})
                    await conn.commit()
                except BaseException:
                    await conn.invalidate()
                    raise

    async def orphans(self):
        def candidates():
            from itertools import islice

            if not self.objects.bucket_exists(self.bucket):
                return []
            keys = self.objects.list_objects(
                self.bucket, recursive=True, start_after=self.object_cursor,
            )
            return list(islice(keys, 32))

        objects = await asyncio.to_thread(candidates)
        for item in objects:
            self.object_cursor = item.object_name
            if item.last_modified > datetime.now(timezone.utc) - self.orphan_grace:
                continue
            try:
                _, doc_id, _ = item.object_name.split("/", 2)
                doc_id = UUID(doc_id)
            except ValueError:
                continue
            async with self.engine.connect() as conn:
                present = await conn.scalar(text("SELECT true FROM documents WHERE id=:id"), {"id": doc_id})
            if not present:
                await asyncio.to_thread(self.objects.remove_object, self.bucket, item.object_name)
        if len(objects) < 32:
            self.object_cursor = None
