import asyncio
import base64
import hashlib
import io
import json
import logging
import os
import random
import subprocess
import sys
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import UUID, uuid5

import httpx
from qdrant_client import AsyncQdrantClient, models
from sqlalchemy import text
from redis.asyncio import Redis

from .budget import Budget
from .chunks import normalize
from .lexical import index_text
from .config import Settings
from .database import connect
from .openrouter import OpenRouter, ProviderConfigurationError, ProviderUnavailable
from .storage import storage
from .telemetry import measure

log = logging.getLogger(__name__)


class ObsoleteJob(Exception):
    pass


class InvalidDocument(Exception):
    pass


def selector(document_id):
    return models.Filter(must=[
        models.FieldCondition(key="document_id", match=models.MatchValue(value=str(document_id)))
    ])


def lock_key(document_id):
    return int.from_bytes(hashlib.sha256(document_id.bytes).digest()[:8], "big", signed=True)


class Jobs:
    def __init__(self, settings, engine, objects, vectors, provider):
        self.settings = settings
        self.engine = engine
        self.objects = objects
        self.vectors = vectors
        self.provider = provider
        self.bucket = settings.minio_bucket

    async def claim(self, event_id, doc_id, version):
        async with self.engine.begin() as conn:
            result = await conn.execute(text("""
                UPDATE outbox_events e SET status='PROCESSING', attempts=attempts+1,
                    lease_token=gen_random_uuid(), lease_expires_at=now()+interval '12 minutes'
                FROM documents d
                WHERE e.id=:event AND e.document_id=:doc AND e.version=:version
                AND d.id=e.document_id AND e.attempts < 6
                AND (e.status='PENDING' OR (e.status='PROCESSING' AND e.lease_expires_at < now()))
                AND e.next_attempt_at <= now() AND d.version=e.version
                AND ((e.event_type='ingest' AND d.status IN ('PENDING','PROCESSING')
                      AND d.external_processing_allowed
                      AND NOT EXISTS (SELECT 1 FROM embedding_indexes WHERE status='STAGING'))
                     OR (e.event_type='cleanup' AND d.status='DELETED'))
                RETURNING e.*, d.tenant_id, d.storage_key, d.mime, now() AS started_at
            """), {"event": event_id, "doc": doc_id, "version": version})
            job = result.mappings().one_or_none()
            if job:
                if job["event_type"] == "ingest":
                    await conn.execute(text("""
                        UPDATE documents SET status='PROCESSING' WHERE id=:doc AND version=:version
                        AND status IN ('PENDING','PROCESSING')
                    """), {"doc": doc_id, "version": version})
                else:
                    await conn.execute(text("""
                        UPDATE documents SET cleanup_status='PROCESSING'
                        WHERE id=:doc AND version=:version AND status='DELETED'
                    """), {"doc": doc_id, "version": version})
            return job

    @staticmethod
    def params(job):
        return {"event": job["id"], "doc": job["document_id"], "version": job["version"],
                "token": job["lease_token"]}

    async def check(self, job):
        async with self.engine.connect() as conn:
            valid = await conn.scalar(text("""
                SELECT true FROM outbox_events e JOIN documents d ON d.id=e.document_id
                WHERE e.id=:event AND e.lease_token=:token AND e.status='PROCESSING'
                AND e.lease_expires_at > now() AND d.version=:version
                AND ((e.event_type='ingest' AND d.status='PROCESSING' AND d.external_processing_allowed)
                    OR (e.event_type='cleanup' AND d.status='DELETED'))
            """), self.params(job))
        if not valid:
            raise ObsoleteJob()

    @asynccontextmanager
    async def writer(self, job):
        key = lock_key(job["document_id"])
        async with self.engine.connect() as conn:
            try:
                async with asyncio.timeout(25):
                    while not await conn.scalar(text("SELECT pg_try_advisory_lock(:k)"), {"k": key}):
                        await conn.rollback()
                        await asyncio.sleep(0.25)
                await conn.rollback()
                await self.check(job)
                yield conn
            finally:
                if not conn.invalidated:
                    try:
                        await conn.rollback()
                        await conn.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": key})
                        await conn.commit()
                    except BaseException:
                        await conn.invalidate()
                        raise

    async def status(self, job, *, success=False, permanent=False, code=None):
        params = {**self.params(job), "code": code}
        async with self.engine.begin() as conn:
            valid = await conn.scalar(text("""
                SELECT true FROM outbox_events WHERE id=:event
                AND status='PROCESSING' AND lease_token=:token AND lease_expires_at > now()
                FOR UPDATE
            """), params)
            if not valid:
                return
            if success and job["event_type"] == "ingest":
                doc = await conn.scalar(text("""
                    UPDATE documents SET status='READY', error_code=NULL WHERE id=:doc
                    AND status='PROCESSING' AND version=:version AND external_processing_allowed
                    AND NOT EXISTS (SELECT 1 FROM embedding_indexes WHERE status='STAGING')
                    AND NOT EXISTS (
                        SELECT 1 FROM document_chunks c JOIN embedding_indexes i ON i.id=c.embedding_index_id
                        WHERE c.document_id=:doc AND c.version=:version AND i.status <> 'ACTIVE'
                    ) RETURNING id
                """), params)
                if not doc:
                    raise ProviderUnavailable('Publication is no longer eligible')
            elif success:
                await conn.execute(text("""
                    UPDATE documents SET cleanup_status='COMPLETE', cleanup_completed_at=now(),
                        filename=NULL, mime=NULL, storage_key=NULL, owner_id=NULL,
                        error_code=NULL, external_processing_allowed=false
                    WHERE id=:doc AND version=:version AND status='DELETED'
                """), params)
            elif permanent or job["attempts"] >= 6:
                permanent = True
                if job["event_type"] == "ingest":
                    await conn.execute(text("""
                        UPDATE documents SET status='FAILED', error_code=:code WHERE id=:doc
                        AND version=:version AND status='PROCESSING'
                    """), params)
                else:
                    await conn.execute(text("""
                        UPDATE documents SET cleanup_status='FAILED' WHERE id=:doc AND version=:version
                    """), params)
            elif job["event_type"] == "cleanup":
                await conn.execute(text("""
                    UPDATE documents SET cleanup_status='PENDING' WHERE id=:doc AND version=:version
                """), params)
            params.update(state="COMPLETE" if success else "FAILED" if permanent else "PENDING",
                          delay=min(60, 2 ** job["attempts"] * random.uniform(.75, 1.25)))
            await conn.execute(text("""
                UPDATE outbox_events SET status=:state, lease_token=NULL, lease_expires_at=NULL,
                    next_attempt_at=now()+make_interval(secs => :delay),
                    dispatch_after=now()
                WHERE id=:event AND lease_token=:token
            """), params)
            await conn.execute(text("""
                INSERT INTO audit_events(tenant_id, document_id, action, outcome, duration_ms)
                VALUES (:tenant, :doc, :action, :outcome,
                        (EXTRACT(EPOCH FROM clock_timestamp()-:started_at)*1000)::integer)
            """), {**params, "tenant": job["tenant_id"], "action": job["event_type"],
                   "started_at": job["started_at"],
                   "outcome": "complete" if success else "failed" if permanent else "retrying"})

    async def cleanup(self, job):
        doc_id = job["document_id"]
        prefix = f"{job['tenant_id']}/{doc_id}/"
        async with self.writer(job) as lock:
            async with lock.begin():
                collections = (await lock.scalars(text("SELECT collection_name FROM embedding_indexes"))).all()
                await lock.execute(text("DELETE FROM document_chunks WHERE document_id=:doc"), {"doc": doc_id})
            for collection in collections:
                await self.check(job)
                if await self.vectors.collection_exists(collection):
                    await self.vectors.delete(collection, models.FilterSelector(filter=selector(doc_id)), wait=True)
                    if (await self.vectors.count(collection, count_filter=selector(doc_id), exact=True)).count:
                        raise RuntimeError("Vector cleanup incomplete")

            def purge():
                for obj in self.objects.list_objects(self.bucket, prefix=prefix, recursive=True):
                    self.objects.remove_object(self.bucket, obj.object_name)
                if next(self.objects.list_objects(self.bucket, prefix=prefix, recursive=True), None):
                    raise RuntimeError("Object cleanup incomplete")

            await self.check(job)
            if await asyncio.to_thread(self.objects.bucket_exists, self.bucket):
                await asyncio.to_thread(purge)
            await self.status(job, success=True)

    async def ingest(self, job):
        async def guard():
            await self.check(job)

        doc_id = job["document_id"]
        version = job["version"]
        prefix = f"{job['tenant_id']}/{doc_id}/v{version}/"
        async with self.engine.connect() as conn:
            index = (await conn.execute(text("""
                SELECT * FROM embedding_indexes WHERE status='ACTIVE' AND model_id=:model
                AND dimension=:dimension
            """), {"model": self.settings.openrouter_embedding_model,
                   "dimension": self.settings.embedding_dimensions})).mappings().one_or_none()
            if not index:
                raise ProviderConfigurationError("Embedding index unavailable")
            manifest = (await conn.execute(text("""
                SELECT id, content, type, page, embedding_index_id FROM document_chunks WHERE document_id=:doc
                AND version=:version ORDER BY ordinal
            """), {**self.params(job), "index": index["id"]})).mappings().all()

        if manifest and manifest[0]["embedding_index_id"] != index["id"]:
            async with self.writer(job) as lock:
                async with lock.begin():
                    await lock.execute(text("""
                        UPDATE document_chunks SET embedding_index_id=:index
                        WHERE document_id=:doc AND version=:version
                    """), {**self.params(job), "index": index["id"]})

        if not manifest:
            chunks = []
            pages = {}
            with tempfile.TemporaryDirectory() as raw:
                path = Path(raw)
                await guard()
                await asyncio.to_thread(self.objects.fget_object, self.bucket, job["storage_key"], str(path / "source"))
                result = await asyncio.to_thread(
                    subprocess.run, [sys.executable, "-m", "apps.api.parsing", str(path / "source"),
                                     job["mime"], str(path / "units")],
                    env={"PATH": os.defpath}, timeout=45, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
                if result.returncode:
                    raise InvalidDocument()
                with (path / "units").open(encoding="utf-8") as units:
                    for ordinal, line in enumerate(units):
                        unit = json.loads(line)
                        if "png" not in unit:
                            key = pages.get(unit["source"].get("page"))
                            chunks.extend(normalize(unit, "native", artifact_key=key))
                            continue
                        png = base64.b64decode(unit["png"], validate=True)
                        preview = unit["type"] == "preview"
                        answer = None if preview else await self.provider.vision(png, guard)
                        name = f"{prefix}source-{ordinal}.png"
                        async with self.writer(job):
                            await asyncio.to_thread(self.objects.put_object, self.bucket, name,
                                                    io.BytesIO(png), len(png), "image/png")
                        if preview:
                            pages[unit["source"]["page"]] = name
                            continue
                        evidence = [
                            {**unit, "type": "text", "text": answer.ocr_text},
                            {**unit, "type": "image", "text": answer.description},
                        ]
                        if answer.rows or answer.headers:
                            evidence.append({**unit, "type": "table", "headers": answer.headers, "rows": answer.rows})
                        for item in evidence:
                            chunks.extend(normalize(item, "openrouter_vision", self.settings.openrouter_vision_model,
                                                    answer.uncertain, name))
            if not chunks:
                raise InvalidDocument()
            manifest = []
            async with self.writer(job) as lock:
                async with lock.begin():
                    for ordinal, chunk in enumerate(chunks):
                        chunk_id = uuid5(doc_id, f"{version}:{ordinal}")
                        chunk.update(id=chunk_id, doc=doc_id, version=version, ordinal=ordinal, index=index["id"])
                        for field in ("source_ref", "structured_table_json"):
                            if chunk[field] is not None:
                                chunk[field] = json.dumps(chunk[field], ensure_ascii=False)
                        chunk["search_terms"] = index_text(chunk["content"])
                        await lock.execute(text("""
                            INSERT INTO document_chunks
                              (id, document_id, version, ordinal, type, page, section, source_ref, content,
                               artifact_key, structured_table_json, extraction_method, uncertainty,
                               extraction_model, embedding_index_id, search_vector)
                            VALUES (:id, :doc, :version, :ordinal, :type, :page, :section,
                                    CAST(:source_ref AS jsonb), :content, :artifact_key,
                                    CAST(:structured_table_json AS jsonb), :extraction_method, :uncertainty,
                                    :extraction_model, :index, to_tsvector('simple', :search_terms))
                            ON CONFLICT (id) DO NOTHING
                        """), chunk)
                        manifest.append(chunk)

        for start in range(0, len(manifest), 32):
            batch = manifest[start:start + 32]
            vectors = await self.provider.embed([item["content"] for item in batch], guard)
            points = [
                models.PointStruct(id=str(item["id"]), vector=vector, payload={
                    "tenant_id": str(job["tenant_id"]), "document_id": str(doc_id),
                    "version": version, "chunk_id": str(item["id"]),
                    "embedding_index_id": str(index["id"]), "type": item["type"], "page": item["page"],
                }) for item, vector in zip(batch, vectors, strict=True)
            ]
            async with self.writer(job):
                ack = await self.vectors.upsert(index["collection_name"], points, wait=True)
                if ack.status != models.UpdateStatus.COMPLETED:
                    raise RuntimeError("Index write unconfirmed")
        await self.status(job, success=True)

    async def run(self, event_id, doc_id, version):
        job = await self.claim(UUID(event_id), UUID(doc_id), version)
        if not job:
            return
        try:
            with measure(f"document.{job['event_type']}"):
                if job["event_type"] == "cleanup":
                    await self.cleanup(job)
                else:
                    await self.ingest(job)
        except ObsoleteJob:
            return
        except (InvalidDocument, subprocess.TimeoutExpired):
            await self.status(job, permanent=True, code="QUARANTINED")
        except (ProviderConfigurationError, ProviderUnavailable):
            await self.status(job, code="INFERENCE_UNAVAILABLE")
        except Exception:
            log.warning("Document job failed", extra={"event_id": event_id, "type": job["event_type"]})
            await self.status(job, code="PROCESSING_FAILED")


async def run_job(event_id, doc_id, version):
    settings = Settings()
    engine = connect(settings.database_url.get_secret_value())
    vectors = AsyncQdrantClient(url=settings.qdrant_url, timeout=10)
    try:
        async with (
            httpx.AsyncClient(trust_env=False) as client,
            Redis.from_url(settings.redis_url, socket_timeout=3) as broker,
        ):
            budget = Budget(settings, engine, broker, "ingestion")
            jobs = Jobs(settings, engine, storage(settings), vectors, OpenRouter(settings, client, budget))
            await jobs.run(event_id, doc_id, version)
    finally:
        await vectors.close()
        await engine.dispose()
