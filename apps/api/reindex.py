"""Rebuild a verified generation, leaving it inaccessible until the atomic switch."""

from collections import defaultdict
from uuid import uuid4

from qdrant_client import AsyncQdrantClient, models
from sqlalchemy import text

from .indexes import configure_collection
from .jobs import lock_key
from .openrouter import ProviderError


async def rebuild(config, engine, provider):
    generation = uuid4()
    collection = f"policy_chunks_{generation.hex}"
    model = config.openrouter_embedding_model
    dimension = config.embedding_dimensions
    vectors = AsyncQdrantClient(url=config.qdrant_url, timeout=10)
    try:
        async with engine.begin() as conn:
            await conn.execute(text("LOCK TABLE embedding_indexes IN SHARE ROW EXCLUSIVE MODE"))
            previous = await conn.scalar(text("SELECT id FROM embedding_indexes WHERE status='ACTIVE'"))
            if previous is None:
                raise ProviderError("Bootstrap the initial generation first")
            if await conn.scalar(text("SELECT true FROM embedding_indexes WHERE status='STAGING'")):
                raise ProviderError("A staged rebuild already exists")
            await conn.execute(text("""
                INSERT INTO embedding_indexes (id,model_id,dimension,distance_metric,collection_name,status)
                VALUES (:id,:model,:dim,'cosine',:name,'STAGING')
            """), {"id": generation, "model": model, "dim": dimension, "name": collection})
        await configure_collection(vectors, collection, dimension)
        async with engine.connect() as conn:
            entries = (await conn.execute(text("""
                SELECT c.id,c.document_id,c.version,c.type,c.page,c.content,d.tenant_id
                FROM document_chunks c JOIN documents d ON d.id=c.document_id AND d.version=c.version
                WHERE d.status='READY' AND d.external_processing_allowed
                ORDER BY c.document_id,c.ordinal
            """))).mappings().all()
        by_document = defaultdict(list)
        for row in entries:
            by_document[row["document_id"]].append(row)
        written = set()
        for document_id, rows in by_document.items():
            version = rows[0]["version"]
            params = {"doc": document_id, "version": version}

            async def guard():
                async with engine.connect() as authority:
                    return await eligible(authority, params, required=True)

            for start in range(0, len(rows), 32):
                batch = rows[start:start + 32]
                try:
                    values = await provider.embed([item["content"] for item in batch], guard)
                except DeletedDuringRebuild:
                    break
                async with engine.connect() as conn:
                    key = lock_key(document_id)
                    acquired = await conn.scalar(text("SELECT pg_try_advisory_lock(:key)"), {"key": key})
                    if not acquired:
                        raise ProviderError("Document busy during reindex; rerun after it settles")
                    await conn.rollback()
                    try:
                        if not await eligible(conn, params, required=False):
                            break
                        await conn.rollback()
                        points = [models.PointStruct(id=str(row["id"]), vector=value, payload={
                            "tenant_id": str(row["tenant_id"]), "document_id": str(document_id),
                            "version": version, "chunk_id": str(row["id"]),
                            "embedding_index_id": str(generation), "type": row["type"], "page": row["page"],
                        }) for row, value in zip(batch, values, strict=True)]
                        ack = await vectors.upsert(collection, points, wait=True)
                        if ack.status != models.UpdateStatus.COMPLETED:
                            raise ProviderError("Staged upsert not acknowledged")
                        found = await vectors.retrieve(collection, ids=[point.id for point in points], with_payload=False)
                        if {record.id for record in found} != {point.id for point in points}:
                            raise ProviderError("Staged coverage verification failed")
                        written.update(row["id"] for row in batch)
                    finally:
                        try:
                            await conn.rollback()
                            await conn.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": key})
                            await conn.commit()
                        except BaseException:
                            await conn.invalidate()
                            raise
        async with engine.begin() as conn:
            await conn.execute(text("SET LOCAL lock_timeout = '5s'"))
            await conn.execute(text("LOCK TABLE documents, document_chunks IN SHARE ROW EXCLUSIVE MODE"))
            current = set((await conn.scalars(text("""
                SELECT c.id FROM document_chunks c JOIN documents d ON d.id=c.document_id AND d.version=c.version
                WHERE d.status='READY'
            """))).all())
            if not current.issubset(written):
                raise ProviderError("Rebuild incomplete. The current generation remains active.")
            await conn.execute(text("UPDATE embedding_indexes SET status='RETIRED' WHERE id=:old"), {"old": previous})
            await conn.execute(text("UPDATE embedding_indexes SET status='ACTIVE' WHERE id=:new"), {"new": generation})
            if current:
                await conn.execute(text("""
                    UPDATE document_chunks SET embedding_index_id=:new WHERE id=ANY(CAST(:ids AS uuid[]))
                """), {"new": generation, "ids": list(current)})
    except BaseException:
        async with engine.begin() as conn:
            await conn.execute(text("UPDATE embedding_indexes SET status='RETIRED' WHERE id=:id AND status='STAGING'"),
                               {"id": generation})
        raise
    finally:
        await vectors.close()


class DeletedDuringRebuild(Exception):
    pass


async def eligible(conn, params, *, required):
    valid = await conn.scalar(text("""
        SELECT true FROM documents WHERE id=:doc AND version=:version
        AND status='READY' AND external_processing_allowed
    """), params)
    if required and not valid:
        raise DeletedDuringRebuild()
    return valid
