"""Explicit synthetic HTTP stack for Locust. Never start with a real OpenRouter key."""

import asyncio
import io
import json
import os
from contextlib import asynccontextmanager
from uuid import uuid4

import httpx
import pymupdf
from argon2 import PasswordHasher
from fastapi import FastAPI
from pydantic import SecretStr
from qdrant_client import AsyncQdrantClient
from sqlalchemy import text

from apps.api.config import Settings
from apps.api.indexes import bootstrap
from apps.api.jobs import Jobs
from apps.api.main import create_app
from apps.api.openrouter import OpenRouter
from apps.api.storage import ensure_bucket


base = Settings()
if base.openrouter_api_key.get_secret_value() or os.getenv("ENABLE_SYNTHETIC_LOAD") != "1":
    raise RuntimeError("The test stack requires explicit mock enablement and no OpenRouter key")
settings = base.model_copy(update={
    "embedding_dimensions": 3, "openrouter_api_key": SecretStr("synthetic-load-only"),
    "query_daily_budget_microusd": 1_000_000_000,
    "ingestion_daily_budget_microusd": 1_000_000_000,
})
app = create_app(settings)
production_lifespan = app.router.lifespan_context


async def simulated_provider(request):
    assert request.url.host == "openrouter.ai"
    body = json.loads(request.content)
    if request.url.path.endswith("embeddings"):
        await asyncio.sleep(.075)
        inputs = body["input"] if isinstance(body["input"], list) else [body["input"]]
        return httpx.Response(200, json={"model": body["model"], "data": [
            {"index": index, "embedding": [1, 0, 0]} for index, _ in enumerate(inputs)
        ]})
    if request.url.path.endswith("responses"):
        return httpx.Response(200, json={"status": "completed", "output": [
            {"type": "message", "content": [{"type": "output_text", "text": json.dumps({
                "ocr_text": "Call the claims desk", "headers": [], "rows": [],
                "description": "Claim process diagram", "uncertain": False,
            })}]},
        ]})
    if request.url.path.endswith("rerank"):
        await asyncio.sleep(.125)
        assert all("PRIVATE-LOAD-MARKER" not in item for item in body["documents"])
        return httpx.Response(200, json={"results": [
            {"index": index, "relevance_score": .9} for index in range(body["top_n"])
        ]})
    if request.url.path.endswith("completions"):
        await asyncio.sleep(.55)
        assert "PRIVATE-LOAD-MARKER" not in json.dumps(body)
        return httpx.Response(200, text=(
            'data: {"choices":[{"delta":{"content":"The limit is THB 2500. [[S1]]\\n"}}]}\n\n'
            'data: [DONE]\n\n'
        ))
    raise AssertionError("Unexpected operation in native-text load fixture")


async def prepare(app, jobs, vectors):
    password = os.environ["SYNTHETIC_LOAD_PASSWORD"]
    digest = PasswordHasher().hash(password)
    async with app.state.sessions.begin() as db:
        tenant = await db.scalar(text("""
            INSERT INTO tenants(name) VALUES ('Load Test')
            ON CONFLICT (name) DO UPDATE SET name=excluded.name RETURNING id
        """))
        users = []
        for index in range(21):
            users.append(await db.scalar(text("""
                INSERT INTO users(tenant_id,email,password_hash) VALUES (:tenant,:email,:hash)
                ON CONFLICT (email) DO UPDATE SET password_hash=excluded.password_hash RETURNING id
            """), {"tenant": tenant, "email": f"load{index}@example.test", "hash": digest}))
    await asyncio.to_thread(ensure_bucket, app.state.objects, settings.minio_bucket)
    for private in (False, True):
        document_id = uuid4()
        key = f"{tenant}/{document_id}/original"
        message = "PRIVATE-LOAD-MARKER forbidden synthetic document." if private else (
            "Synthetic motor policy. Roadside assistance limit THB 2500."
        )
        with pymupdf.open() as pdf:
            pdf.new_page().insert_text((70, 70), message)
            original = pdf.tobytes()
        await asyncio.to_thread(app.state.objects.put_object, settings.minio_bucket, key,
                                io.BytesIO(original), len(original), "application/pdf")
        async with app.state.sessions.begin() as db:
            await db.execute(text("""
                INSERT INTO documents(id,tenant_id,owner_id,filename,mime,storage_key,external_processing_allowed)
                VALUES (:id,:tenant,:owner,'synthetic.pdf','application/pdf',:key,true)
            """), {"id": document_id, "tenant": tenant, "owner": users[-1], "key": key})
            if not private:
                await db.execute(text("""
                    INSERT INTO document_user_grants(tenant_id,document_id,user_id)
                    SELECT :tenant,:doc,unnest(CAST(:users AS uuid[]))
                """), {"tenant": tenant, "doc": document_id, "users": users[:-1]})
            event = await db.scalar(text("""
                INSERT INTO outbox_events(event_type,document_id,version)
                VALUES ('ingest',:doc,1) RETURNING id
            """), {"doc": document_id})
        await jobs.run(str(event), str(document_id), 1)


async def work(app, jobs):
    while True:
        async with app.state.sessions() as db:
            due = (await db.execute(text("""
                SELECT id,document_id,version FROM outbox_events
                WHERE status='PENDING' AND next_attempt_at<=now()
                ORDER BY event_type,next_attempt_at LIMIT 3
            """))).all()
        await asyncio.gather(*(jobs.run(str(job), str(doc), version) for job, doc, version in due))
        await asyncio.sleep(.2)


@asynccontextmanager
async def test_lifespan(app: FastAPI):
    async with production_lifespan(app):
        await bootstrap(settings, app.state.engine)
        vectors = AsyncQdrantClient(url=settings.qdrant_url, timeout=10)
        async with httpx.AsyncClient(transport=httpx.MockTransport(simulated_provider)) as mock:
            app.state.http = mock
            jobs = Jobs(settings, app.state.engine, app.state.objects, vectors, OpenRouter(settings, mock))
            await prepare(app, jobs, vectors)
            task = asyncio.create_task(work(app, jobs))
            try:
                yield
            finally:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
                await vectors.close()


app.router.lifespan_context = test_lifespan
