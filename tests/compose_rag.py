"""Mock OpenRouter, exercise real Compose database, object store and vectors."""

import asyncio
import io
import json
from datetime import timedelta
from unittest.mock import patch
from uuid import UUID, uuid4

import httpx
import pymupdf
from docx import Document
from PIL import Image, ImageDraw
from qdrant_client import AsyncQdrantClient, models
from sqlalchemy import text

from apps.api.chat import Search
from apps.api.config import Settings
from apps.api.indexes import bootstrap
from apps.api.jobs import Jobs, selector
from apps.api.main import create_app
from apps.api.openrouter import OpenRouter
from apps.api.reindex import rebuild
from apps.api.reconcile import Reconcile


async def wait_event(app, doc, kind):
    async with app.state.sessions() as db:
        return (await db.execute(text("""
            SELECT id, version FROM outbox_events WHERE document_id=:id AND event_type=:kind
        """), {"id": doc, "kind": kind})).one()


class Reply(httpx.AsyncByteStream):
    def __init__(self, revoke, segments=None):
        self.revoke = revoke
        self.segments = segments or ("Roadside assistance is covered. [[S1]]\n", "The limit is 2,500 THB. [[S1]]\n")

    async def __aiter__(self):
        for sentence in self.segments:
            data = json.dumps({"choices": [{"delta": {"content": sentence}}]})
            yield f"data: {data}\n\n".encode()
            if self.revoke:
                await self.revoke()
                self.revoke = None
        yield b"data: [DONE]\n\n"


async def main():
    settings = Settings().model_copy(update={
        "embedding_dimensions": 3, "query_daily_budget_microusd": 50_000_000,
    })
    if settings.openrouter_api_key.get_secret_value():
        raise RuntimeError("Test requires an isolated no-key stack")
    from pydantic import SecretStr
    settings = settings.model_copy(update={"openrouter_api_key": SecretStr("test-only")})
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        from apps.api.auth import hasher

        password = uuid4().hex
        emails = [f"rag-{uuid4().hex}@example.test" for _ in range(2)]
        async with app.state.sessions.begin() as db:
            tenant = await db.scalar(text("INSERT INTO tenants(name) VALUES (gen_random_uuid()::text) RETURNING id"))
            ids = []
            for email in emails:
                ids.append(await db.scalar(text("""
                    INSERT INTO users(tenant_id,email,password_hash) VALUES (:tenant,:email,:secret) RETURNING id
                """), {"tenant": tenant, "email": email, "secret": hasher.hash(password)}))
        await bootstrap(settings, app.state.engine)
        vectors = AsyncQdrantClient(url=settings.qdrant_url, timeout=6)
        async with app.state.sessions() as db:
            active_collection = await db.scalar(text("SELECT collection_name FROM embedding_indexes WHERE status='ACTIVE'"))
        sent_paths = []
        revoke_hook = None
        malformed_embedding = False

        async def provider(request):
            assert request.url.host == "openrouter.ai"
            path = request.url.path.split("/")[-1]
            sent_paths.append(path)
            body = json.loads(request.content)
            if path == "responses":
                assert body["input"][0]["content"][1]["image_url"].startswith("data:image/png;base64,")
                return httpx.Response(200, json={"status": "completed", "output": [
                    {"type": "message", "content": [{"type": "output_text", "text": json.dumps({
                        "ocr_text": "Call the claims desk", "headers": [], "rows": [],
                        "description": "Claim process diagram", "uncertain": False,
                    })}]},
                ]})
            if path == "embeddings":
                items = body["input"]
                if isinstance(items, str):
                    items = [items]
                return httpx.Response(200, json={"model": body["model"], "data": [
                    {"index": i, "embedding": [1] if malformed_embedding else [1, 0, 0]}
                    for i, _ in enumerate(items)
                ]})
            if path == "rerank":
                assert all("PRIVATE-OSPREY" not in item for item in body["documents"])
                preferred = []
                if "EN-SYN-04" in body["query"]:
                    preferred = [
                        i for i, item in enumerate(body["documents"])
                        if item.startswith("Table in EN-SYN-04:") and "2800" in item
                    ]
                    assert preferred, "The table dropped out before reranking"
                if "step two" in body["query"]:
                    preferred = [
                        i for i, item in enumerate(body["documents"])
                        if item.startswith(("Figure:", "Figure in ")) and "Call the claims desk" in item
                    ]
                    assert preferred, "The cited figure was missing"
                ordering = preferred + [i for i in range(len(body["documents"])) if i not in preferred]
                return httpx.Response(200, json={"results": [
                    {"index": i, "relevance_score": 0.95 - rank * 0.01}
                    for rank, i in enumerate(ordering[:body["top_n"]])
                ]})
            if path == "completions":
                assert "PRIVATE-OSPREY" not in json.dumps(body)
                question = json.loads(body["messages"][-1]["content"])["question"]
                if "EN-SYN-04" in question:
                    return httpx.Response(200, stream=Reply(None, ["The limit is 2,800 THB. [[S1]]\n"]))
                if "step two" in question:
                    return httpx.Response(200, stream=Reply(None, ["Call the claims desk.\n", "[", "S1]\n"]))
                return httpx.Response(200, stream=Reply(revoke_hook))
            raise AssertionError(f"Unexpected upstream operation {path}")

        async with (
            httpx.AsyncClient(transport=httpx.MockTransport(provider)) as mock,
            httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=settings.web_origin,
                              headers={"Origin": settings.web_origin}) as alice,
            httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=settings.web_origin,
                              headers={"Origin": settings.web_origin}) as bob,
        ):
            app.state.http = mock
            jobs = Jobs(settings, app.state.engine, app.state.objects, vectors, OpenRouter(settings, mock))
            for client, email in zip((alice, bob), emails):
                assert (await client.post("/api/auth/login", json={"email": email, "password": password})).status_code == 200

            async def upload_payload(filename, payload, mime, run=True):
                result = await alice.post("/api/documents", files={"file": (filename, payload, mime)},
                                          data={"external_processing_acknowledged": "true"})
                assert result.status_code == 202, result.text
                doc = UUID(result.json()["document_id"])
                job, version = await wait_event(app, doc, "ingest")
                if not run:
                    return doc, job, version
                await jobs.run(str(job), str(doc), version)
                calls = len(sent_paths)
                await jobs.run(str(job), str(doc), version)
                assert calls == len(sent_paths)
                details = await alice.get(f"/api/documents/{doc}")
                assert details.json()["status"] == "READY", details.text
                return doc

            async def add(private, run=True):
                image = Image.new("RGB", (460, 160), "white")
                ImageDraw.Draw(image).text((15, 45), "Call the claims desk", fill="black", font_size=30)
                crop = io.BytesIO()
                image.save(crop, format="PNG")
                with pymupdf.open() as pdf:
                    page = pdf.new_page()
                    page.insert_text((40, 72), "Roadside assistance is covered. Limit 2,500 THB.")
                    if private:
                        page.insert_text((40, 102), "PRIVATE-OSPREY synthetic policy code.")
                    else:
                        page.insert_image(pymupdf.Rect(40, 250, 400, 380), stream=crop.getvalue())
                    payload = pdf.tobytes()
                return await upload_payload("synthetic.pdf", payload, "application/pdf", run)

            private = await add(True)
            public = await add(False)
            count = len(sent_paths)
            empty = await bob.post("/api/chat", json={"question": "Any private policy?", "document_ids": [str(private)]})
            assert "abstained" in empty.text and len(sent_paths) == count, empty.text
            path = f"/api/documents/{public}"
            grant = await alice.post(path + "/permissions", json={
                "principal_type": "user", "principal_id": str(ids[1]),
            })
            assert grant.status_code == 200, grant.text

            normal = await bob.post("/api/chat", json={"question": "What is covered?"})
            assert "event: sources" in normal.text and "event: delta" in normal.text, normal.text
            assert "answered" in normal.text, normal.text
            source_frame = next(frame for frame in normal.text.split("\n\n") if frame.startswith("event: sources"))
            references = json.loads(source_frame.split("data: ", 1)[1])
            for source in references:
                assert (await bob.get(source["url"])).status_code == 200

            document = Document()
            document.add_heading("EN-SYN-04", level=1)
            document.add_paragraph("Roadside assistance eligibility.")
            grid = document.add_table(rows=2, cols=2)
            for row, values in zip(grid.rows, (("Benefit", "Amount (THB)"), ("Limit", "2800")), strict=True):
                for cell, value in zip(row.cells, values, strict=True):
                    cell.text = value
            buffer = io.BytesIO()
            document.save(buffer)
            policy = await upload_payload("EN-SYN-04.docx", buffer.getvalue(),
                                          "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
            shared = await alice.post(f"/api/documents/{policy}/permissions", json={
                "principal_type": "user", "principal_id": str(ids[1]),
            })
            assert shared.status_code == 200, shared.text

            original_query = AsyncQdrantClient.query_points
            table_filter = models.FieldCondition(key="type", match=models.MatchValue(value="table"))

            async def replay_dense_miss(client, **kwargs):
                query_filter = kwargs["query_filter"]
                if table_filter not in query_filter.must:
                    kwargs["query_filter"] = query_filter.model_copy(update={"must_not": [table_filter]})
                return await original_query(client, **kwargs)

            with patch.object(AsyncQdrantClient, "query_points", replay_dense_miss):
                numeric = await bob.post("/api/chat", json={
                    "question": "What is the limit for EN-SYN-04?",
                    "document_ids": [str(policy), str(private)],
                })
            assert "answered" in numeric.text and "2,800 THB. [[S1]]" in numeric.text, numeric.text
            assert str(policy) in numeric.text and str(private) not in numeric.text

            original_expand = Search.expand_tables

            async def revoke_table_access(search, *args):
                candidates = await original_expand(search, *args)
                revoked = await alice.delete(f"/api/documents/{policy}/permissions/{shared.json()['id']}")
                assert revoked.status_code == 204
                return candidates

            sent_before = len(sent_paths)
            with patch.object(Search, "expand_tables", revoke_table_access):
                withdrawn = await bob.post("/api/chat", json={
                    "question": "What is the limit for EN-SYN-04?", "document_ids": [str(policy)],
                })
            assert "evidence_unavailable" in withdrawn.text, withdrawn.text
            assert sent_paths[sent_before:] == ["embeddings"]

            figure = await bob.post("/api/chat", json={
                "question": "What is step two?", "document_ids": [str(public)],
            })
            assert "answered" in figure.text and "Call the claims desk. [[S1]]" in figure.text, figure.text
            print("PASS recovery of a table missed by dense retrieval and a wrapped figure citation")

            async def revoke():
                response = await alice.delete(path + "/permissions/" + grant.json()["id"])
                assert response.status_code == 204

            revoke_hook = revoke
            revoked = await bob.post("/api/chat", json={"question": "What is covered?"})
            assert "evidence_unavailable" in revoked.text, revoked.text
            assert "2,500 THB" not in revoked.text, revoked.text
            print("PASS mixed PDF ingestion, authorized provider payloads, citations and midstream revocation")

            async with app.state.sessions.begin() as db:
                await db.execute(text(f"""
                    ALTER TABLE audit_events ADD CONSTRAINT test_reject_delete
                    CHECK (action <> 'delete' OR document_id <> '{public}')
                """))
            try:
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
                    base_url=settings.web_origin, headers={"Origin": settings.web_origin},
                    cookies=alice.cookies,
                ) as failing:
                    assert (await failing.delete(path)).status_code == 503
                assert (await alice.get(path)).json()["status"] == "READY"
            finally:
                async with app.state.sessions.begin() as db:
                    await db.execute(text("ALTER TABLE audit_events DROP CONSTRAINT test_reject_delete"))
            assert (await alice.delete(path)).status_code == 202
            job, version = await wait_event(app, public, "cleanup")
            await jobs.run(str(job), str(public), version)
            count = await vectors.count(active_collection, count_filter=selector(public), exact=True)
            assert count.count == 0
            async with app.state.sessions() as db:
                row = (await db.execute(text("""
                    SELECT cleanup_status, filename, storage_key FROM documents WHERE id=:doc
                """), {"doc": public})).one()
                assert tuple(row) == ("COMPLETE", None, None)
            print("PASS verified vector and object purge with non-content tombstone")

            late, late_job, late_version = await add(False, run=False)
            late_path = f"/api/documents/{late}"
            async with app.state.sessions.begin() as db:
                await db.execute(text("""
                    UPDATE outbox_events SET status='PROCESSING', lease_expires_at=now()-interval '1 second',
                    lease_token=gen_random_uuid(), attempts=1 WHERE id=:job
                """), {"job": late_job})
            original_upsert = vectors.upsert

            async def competing_upsert(*args, **kwargs):
                assert (await alice.delete(late_path)).status_code == 202
                return await original_upsert(*args, **kwargs)

            vectors.upsert = competing_upsert
            try:
                await jobs.run(str(late_job), str(late), late_version)
            finally:
                vectors.upsert = original_upsert
            assert (await alice.get(late_path)).status_code == 404
            calls = len(sent_paths)
            await jobs.run(str(late_job), str(late), late_version)
            assert calls == len(sent_paths)
            clean_id, clean_version = await wait_event(app, late, "cleanup")
            original_delete = vectors.delete

            async def offline(*args, **kwargs):
                raise RuntimeError("Test Qdrant outage")

            vectors.delete = offline
            try:
                await jobs.run(str(clean_id), str(late), clean_version)
            finally:
                vectors.delete = original_delete
            assert (await alice.get(late_path + "/download")).status_code == 404
            async with app.state.sessions.begin() as db:
                await db.execute(text("UPDATE outbox_events SET next_attempt_at=now() WHERE id=:id"),
                                 {"id": clean_id})
            await jobs.run(str(clean_id), str(late), clean_version)
            assert (await vectors.count(active_collection, count_filter=selector(late), exact=True)).count == 0
            print("PASS expired lease recovery, duplicate delivery, atomic deletion, stale replay and purge retry")

            orphan = f"{tenant}/{uuid4()}/original"
            app.state.objects.put_object(settings.minio_bucket, orphan, io.BytesIO(b"orphan"), 6)
            reconciler = Reconcile(app.state.engine, app.state.objects, vectors, settings.minio_bucket,
                                   orphan_grace=timedelta(0))
            for _ in range(5):
                await reconciler.orphans()
                found = list(app.state.objects.list_objects(settings.minio_bucket, prefix=orphan, recursive=True))
                if not found:
                    break
            assert not found
            print("PASS orphan object reconciliation")

            malformed = await alice.post("/api/documents",
                                         files={"file": ("broken.pdf", b"%PDF-broken", "application/pdf")},
                                         data={"external_processing_acknowledged": "true"})
            assert malformed.status_code == 202
            malformed_id = UUID(malformed.json()["document_id"])
            event_id, malformed_version = await wait_event(app, malformed_id, "ingest")
            await jobs.run(str(event_id), str(malformed_id), malformed_version)
            malformed_doc = f"/api/documents/{malformed_id}"
            assert (await alice.get(malformed_doc)).json()["error_code"] == "QUARANTINED"
            assert (await alice.get(malformed_doc + "/download")).status_code == 404

            rejected = await alice.post("/api/documents",
                                        files={"file": ("bad.pdf", b"not a pdf", "application/pdf")},
                                        data={"external_processing_acknowledged": "true"})
            assert rejected.status_code == 415
            unacknowledged = await alice.post("/api/documents",
                                              files={"file": ("no.pdf", b"%PDF-placeholder", "application/pdf")},
                                              data={"external_processing_acknowledged": "false"})
            assert unacknowledged.status_code == 422
            print("PASS MIME rejection, disclosure acknowledgement and quarantine")

            retry_doc, retry_event, retry_version = await add(False, run=False)
            async with app.state.sessions.begin() as db:
                await db.execute(text("UPDATE outbox_events SET attempts=5 WHERE id=:id"), {"id": retry_event})
            malformed_embedding = True
            await jobs.run(str(retry_event), str(retry_doc), retry_version)
            malformed_embedding = False
            retry_path = f"/api/documents/{retry_doc}"
            assert (await alice.get(retry_path)).json()["status"] == "FAILED"
            assert (await vectors.count(active_collection, count_filter=selector(retry_doc), exact=True)).count == 0
            assert (await bob.post(retry_path + "/retry")).status_code == 404
            accepted = await alice.post(retry_path + "/retry")
            assert accepted.status_code == 202 and accepted.json()["version"] == 2
            async with app.state.sessions() as db:
                newest = await db.scalar(text("""
                    SELECT id FROM outbox_events WHERE document_id=:doc AND version=2 AND event_type='ingest'
                """), {"doc": retry_doc})
            await jobs.run(str(newest), str(retry_doc), 2)
            assert (await alice.get(retry_path)).json()["status"] == "READY"
            print("PASS partial indexing rejection and owner retry with a new version")

            late_key = f"{tenant}/{late}/v1/late.png"
            app.state.objects.put_object(settings.minio_bucket, late_key, io.BytesIO(b"late"), 4)
            async with app.state.sessions() as db:
                tombstone = (await db.execute(text("""
                    SELECT id,tenant_id,status,version,cleanup_status FROM documents WHERE id=:id
                """), {"id": late})).mappings().one()
            await reconciler.document(tombstone, [active_collection])
            await jobs.run(str(clean_id), str(late), clean_version)
            assert not list(app.state.objects.list_objects(settings.minio_bucket, prefix=late_key, recursive=True))
            print("PASS completed tombstone reopened and removed late object")

            changed = settings.model_copy(update={"openrouter_embedding_model": "mock/reindexed"})
            await rebuild(changed, app.state.engine, OpenRouter(changed, mock))
            assert "embedding_index_unverified" in (await alice.get("/health/ready")).json()["checks_failed"]
            await rebuild(settings, app.state.engine, OpenRouter(settings, mock))
            async with app.state.sessions() as db:
                state = (await db.execute(text("""
                    SELECT i.model_id, i.collection_name, count(c.id) FROM embedding_indexes i
                    JOIN document_chunks c ON c.embedding_index_id=i.id
                    JOIN documents d ON d.id=c.document_id
                    WHERE i.status='ACTIVE' AND d.id=:id GROUP BY i.model_id, i.collection_name
                """), {"id": private})).one()
            assert state.model_id == settings.openrouter_embedding_model and state.collection_name != active_collection
            assert state[2] > 0
            print("PASS same-dimension embedding rebuild and safe switch back")
        await vectors.close()


if __name__ == "__main__":
    asyncio.run(main())
