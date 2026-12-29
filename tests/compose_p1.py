"""P1 integration assertions against a migrated disposable mock Compose project."""

import asyncio
from datetime import timedelta
import json
from types import SimpleNamespace
from uuid import uuid4

import httpx
from fastapi import Request
from pydantic import SecretStr
from sqlalchemy import text

from apps.api.auth import COOKIE, hasher, identity
from apps.api.backfill_lexical import backfill
from apps.api.chat import Chat, EvidenceChanged, Search
from apps.api.config import Settings
from apps.api.jobs import Jobs
from apps.api.lexical import index_text
from apps.api.main import create_app


TERM = "วงเงิน TH-SYN-77"
MARKER = "SYNTHETIC PRIVATE CONTENT"
SOURCE = "Synthetic authorized policy"


async def seed(state):
    suffix = uuid4().hex
    digest = hasher.hash(suffix)
    async with state.sessions.begin() as db:
        async def tenant(name):
            return await db.scalar(text("INSERT INTO tenants(name) VALUES (:name) RETURNING id"),
                                   {"name": f"{name}-{suffix}"})

        local, foreign = await tenant("P1"), await tenant("P1-foreign")

        async def actor(name, tenant_id, role="user"):
            email = f"{name}-{suffix}@example.test"
            uid = await db.scalar(text("""
                INSERT INTO users(tenant_id,email,password_hash,role) VALUES (:tenant,:email,:digest,:role)
                RETURNING id
            """), {"tenant": tenant_id, "email": email, "digest": digest, "role": role})
            return SimpleNamespace(id=uid, email=email, tenant=tenant_id)

        owner = await actor("owner", local)
        reader = await actor("reader", local)
        admin = await actor("admin", local, "admin")
        outsider = await actor("outside", foreign, "admin")
        active = await db.scalar(text("SELECT id FROM embedding_indexes WHERE status='ACTIVE'"))
        retired = await db.scalar(text("""
            INSERT INTO embedding_indexes(model_id,dimension,distance_metric,collection_name,status)
            VALUES ('retired-test',3,'cosine',:name,'RETIRED') RETURNING id
        """), {"name": f"retired_{suffix}"})

        async def doc(user, filename=MARKER, status="READY", version=1, index=active, count=1, legacy=False):
            doc_id = await db.scalar(text("""
                INSERT INTO documents(tenant_id,owner_id,filename,mime,storage_key,status,version)
                VALUES (:tenant,:owner,:name,'text/plain','opaque',:status,:version) RETURNING id
            """), {"tenant": user.tenant, "owner": user.id, "name": filename,
                   "status": status, "version": version})
            content = TERM if filename == SOURCE else f"{TERM} {MARKER} " * 4
            for ordinal in range(count):
                await db.execute(text("""
                    INSERT INTO document_chunks(id,document_id,version,ordinal,type,source_ref,content,
                        extraction_method,embedding_index_id,search_vector)
                    VALUES (:id,:doc,1,:ordinal,'text','{}',:content,'native',:index,to_tsvector('simple',:terms))
                """), {"id": uuid4(), "doc": doc_id, "ordinal": ordinal, "content": content, "index": index,
                       "terms": None if legacy else index_text(content)})
            return doc_id

        good = await doc(owner, SOURCE, legacy=True)
        private = await doc(owner, count=22)
        foreign_doc = await doc(outsider)
        other_scope = await doc(reader, "Another authorized policy")
        stale = await doc(reader, version=2)
        obsolete_index = await doc(reader, index=retired)
        pending = await doc(reader, status="PENDING")
        failed = await doc(owner, status="FAILED", count=0)
        await doc(outsider, status="FAILED", count=0)
        foreign_cleanup = await doc(outsider, status="DELETED", count=0)
        await db.execute(text("""
            UPDATE documents SET cleanup_status='FAILED', deleted_at=now() WHERE id=:doc
        """), {"doc": foreign_cleanup})
        for action, outcome, duration in (("ingest", "failed", 100), (MARKER, "failed", 200)):
            await db.execute(text("""
                INSERT INTO audit_events(tenant_id,document_id,action,outcome,duration_ms)
                VALUES (:tenant,:doc,:action,:outcome,:duration)
            """), {"tenant": local, "doc": failed, "action": action, "outcome": outcome, "duration": duration})
        await db.execute(text("""
            INSERT INTO audit_events(tenant_id,document_id,action,outcome,duration_ms)
            VALUES (:tenant,:doc,'cleanup','failed',9999)
        """), {"tenant": foreign, "doc": foreign_doc})
        await db.execute(text("""
            INSERT INTO document_user_grants(tenant_id,document_id,user_id)
            VALUES (:tenant,:doc,:reader)
        """), {"tenant": local, "doc": good, "reader": reader.id})
    return locals()


async def main():
    base = Settings()
    assert not base.openrouter_api_key.get_secret_value()
    assert not base.hybrid_search_enabled
    config = base.model_copy(update={
        "openrouter_api_key": SecretStr("synthetic-only"),
        "query_daily_budget_microusd": 1_000_000_000,
    })
    app = create_app(config)
    async with app.router.lifespan_context(app):
        state = app.state
        data = SimpleNamespace(**await seed(state))
        options = {"transport": httpx.ASGITransport(app=app), "base_url": config.web_origin,
                   "headers": {"Origin": config.web_origin}}
        async with (httpx.AsyncClient(**options) as reader, httpx.AsyncClient(**options) as owner,
                    httpx.AsyncClient(**options) as admin, httpx.AsyncClient(**options) as outsider):
            for client, user in ((reader, data.reader), (owner, data.owner),
                                 (admin, data.admin), (outsider, data.outsider)):
                (await client.post("/api/auth/login", json={"email": user.email, "password": data.suffix})).raise_for_status()
            request = Request({"type": "http", "app": app, "headers": [
                (b"cookie", f"{COOKIE}={reader.cookies[COOKIE]}".encode())
            ]})
            requested = [data.good, data.private, data.foreign_doc, data.stale, data.obsolete_index, data.pending]
            search = Search(request, await identity(request), Chat(question=TERM, document_ids=requested))
            index = await search.index()
            assert not await search.hybrid_candidates([], index)
            assert not await search.lexical_matches(index)
            assert sum(await asyncio.gather(backfill(state.engine, 1), backfill(state.engine, 1))) == 1
            assert await backfill(state.engine, 1) == 0
            assert [row["id"] for row in await search.lexical_matches(index)] == [data.good]
            search.body.question = "วงเงิน"
            assert [row["id"] for row in await search.lexical_matches(index)] == [data.good]
            search.body.question = "TH-SYN-77"
            assert [row["id"] for row in await search.lexical_matches(index)] == [data.good]
            search.body.question = TERM
            assert not await search.hybrid_candidates([], index)

            operations = []

            async def upstream(request):
                body = json.loads(request.content)
                assert request.url.host == "openrouter.ai" and MARKER not in json.dumps(body)
                if request.url.path.endswith("/embeddings"):
                    operations.append("embed")
                    return httpx.Response(200, json={"model": body["model"], "data": [
                        {"index": 0, "embedding": [1] + [0] * (config.embedding_dimensions - 1)}]})
                if request.url.path.endswith("/rerank"):
                    operations.append("rerank")
                    assert len(body["documents"]) == 1 and TERM in body["documents"][0]
                    return httpx.Response(200, json={"results": [{"index": 0, "relevance_score": .9}]})
                operations.append("generate")
                return httpx.Response(200, text='data: {"choices":[{"delta":{"content":"Approved [[S1]]"}}]}\n\ndata: [DONE]\n\n')

            async with httpx.AsyncClient(transport=httpx.MockTransport(upstream)) as provider:
                state.http = provider
                payload = {"question": TERM, "document_ids": [str(doc) for doc in requested]}
                assert '"status": "abstained"' in (await reader.post("/api/chat", json=payload)).text
                assert operations == ["embed"]
                config.hybrid_search_enabled = True
                result = await reader.post("/api/chat", json=payload)
                assert '"status": "answered"' in result.text and SOURCE in result.text and MARKER not in result.text
                assert operations[-3:] == ["embed", "rerank", "generate"]
                config.hybrid_search_enabled = False
                assert '"status": "abstained"' in (await reader.post("/api/chat", json=payload)).text

            row, = await search.lexical_matches(index)
            async with state.sessions.begin() as db:
                await db.execute(text("DELETE FROM document_user_grants WHERE document_id=:doc"), {"doc": data.good})
            assert not await search.lexical_matches(index)
            try:
                await search.require_evidence({row["chunk_id"]: (row["id"], row["version"])}, index["id"])
            except EvidenceChanged:
                pass
            else:
                raise AssertionError("Revoked evidence remained eligible")

            # Hold the chunk row while backfill and cleanup overlap. Cleanup must win even
            # if backfill observed the old version or is waiting for the locked row.
            async with state.engine.connect() as db:
                async with db.begin():
                    await db.execute(text("UPDATE document_chunks SET search_vector=NULL WHERE document_id=:doc"),
                                     {"doc": data.good})
            async with state.engine.connect() as db:
                async with db.begin():
                    await db.execute(text("SELECT id FROM document_chunks WHERE document_id=:doc FOR UPDATE"),
                                     {"doc": data.good})
                    fill = asyncio.create_task(backfill(state.engine, 1))
                    await asyncio.sleep(.15)
                    assert not fill.done()
                    (await owner.delete(f"/api/documents/{data.good}")).raise_for_status()
                    assert not await search.lexical_matches(index)
                    await db.execute(text("DELETE FROM document_chunks WHERE document_id=:doc"), {"doc": data.good})
            assert await fill == 0
            async with state.sessions.begin() as db:
                assert not await db.scalar(text("SELECT 1 FROM document_chunks WHERE document_id=:doc"), {"doc": data.good})
                await db.execute(text("UPDATE documents SET deleted_at=now()-:lag WHERE id=:doc"),
                                 {"doc": data.good, "lag": timedelta(seconds=120)})

            assert (await reader.get("/api/audit")).status_code == 403
            assert (await admin.get(f"/api/audit?tenant_id={data.foreign}")).status_code == 400
            assert (await admin.get(f"/api/documents/{data.private}")).status_code == 404
            audit = await admin.get("/api/audit")
            assert audit.status_code == 200 and audit.headers["cache-control"] == "private, no-store"
            assert all(value not in audit.text for value in (MARKER, str(data.good), str(data.owner.id), TERM))
            local = audit.json()
            assert local["summary"]["ingestion_failures"] == 1
            assert local["summary"]["cleanup_pending"] == 1
            assert local["summary"]["cleanup_failures"] == 0
            assert local["summary"]["oldest_pending_seconds"] >= 119
            assert local["stage_timings_24h"] == [
                {"stage": "ingest", "attempts": 1, "unsuccessful_attempts": 1, "p95_ms": 100}]
            assert [row["action"] for row in local["events"]] == ["delete", "ingest"]
            separate = (await outsider.get("/api/audit")).json()
            assert separate["summary"]["cleanup_pending"] == 1
            assert separate["summary"]["cleanup_failures"] == 1
            assert separate["stage_timings_24h"][0]["p95_ms"] == 9999

            # Exercise durable cleanup timing in the real worker on the synthetic tombstone.
            async with state.sessions() as db:
                event_id = await db.scalar(text("""
                    SELECT id FROM outbox_events WHERE document_id=:doc AND event_type='cleanup'
                """), {"doc": data.good})
            from qdrant_client import AsyncQdrantClient
            vectors = AsyncQdrantClient(url=config.qdrant_url)
            try:
                await Jobs(config, state.engine, state.objects, vectors, None).run(str(event_id), str(data.good), 2)
            finally:
                await vectors.close()
            completed = (await admin.get("/api/audit")).json()
            assert completed["summary"]["cleanup_pending"] == 0
            assert completed["summary"]["longest_recent_cleanup_seconds"] >= 119
            assert completed["stage_timings_24h"][0]["stage"] == "cleanup"
            assert completed["stage_timings_24h"][0]["attempts"] == 1
    print("P1 lexical authorization, backfill race, rollback and tenant audit passed")


if __name__ == "__main__":
    asyncio.run(main())
