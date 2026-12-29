import asyncio
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from .audit import router as audit_router
from .auth import router as auth_router
from .chat import router as chat_router
from .config import Settings
from .database import connect, sessions
from .documents import MAX_UPLOAD, router as documents_router
from .permissions import router as permissions_router
from .storage import storage
from .upload_limit import UploadLimit


def create_app(settings: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        config = settings or Settings()
        app.state.settings = config
        app.state.objects = storage(config)
        engine = connect(config.database_url.get_secret_value())
        app.state.engine = engine
        app.state.sessions = sessions(engine)
        async with (
            Redis.from_url(config.redis_url, socket_timeout=2) as broker,
            httpx.AsyncClient(timeout=2, trust_env=False) as client,
        ):
            app.state.broker = broker
            app.state.http = client
            try:
                yield
            finally:
                await engine.dispose()

    app = FastAPI(title="Policy Library", lifespan=lifespan)
    app.add_middleware(UploadLimit, limit=MAX_UPLOAD + 64 * 1024)
    app.include_router(auth_router)
    app.include_router(audit_router)
    app.include_router(chat_router)
    app.include_router(documents_router)
    app.include_router(permissions_router)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_request, _error):
        return JSONResponse({"detail": "Invalid request fields"}, status_code=422)

    @app.exception_handler(SQLAlchemyError)
    async def database_error(_request, _error):
        return JSONResponse({"detail": "Document service unavailable"}, status_code=503)

    @app.get("/health/live")
    async def live():
        return {"status": "live"}

    @app.get("/health/ready")
    async def ready(request: Request):
        state = request.app.state
        config = state.settings

        async def postgres():
            async with state.sessions() as session:
                await session.execute(text("SELECT 1 FROM alembic_version"))

        async def probe(url: str):
            (await state.http.get(url)).raise_for_status()

        checks = {
            "postgres": postgres(),
            "redis": state.broker.ping(),
            "qdrant": probe(f"{config.qdrant_url}/readyz"),
            "minio": probe(f"http://{config.minio_endpoint}/minio/health/ready"),
        }
        results = await asyncio.gather(*checks.values(), return_exceptions=True)
        failures = [name for name, result in zip(checks, results) if isinstance(result, Exception)]
        if not config.openrouter_api_key.get_secret_value():
            failures.append("openrouter_key_missing")
        else:
            if config.require_zdr:
                failures.append("openrouter_required_policy_unverified")
            if not config.query_daily_budget_microusd or not config.ingestion_daily_budget_microusd:
                failures.append("openrouter_budget_unset")
            try:
                async with state.sessions() as session:
                    index = (await session.execute(text("""
                        SELECT model_id, dimension, collection_name
                        FROM embedding_indexes WHERE status='ACTIVE'
                    """))).mappings().one_or_none()
                if (index is None or index["model_id"] != config.openrouter_embedding_model
                    or index["dimension"] != config.embedding_dimensions):
                    failures.append("embedding_index_unverified")
                else:
                    result = await state.http.get(f"{config.qdrant_url}/collections/{index['collection_name']}")
                    result.raise_for_status()
                    vector = result.json()["result"]["config"]["params"]["vectors"]
                    if vector["size"] != config.embedding_dimensions or vector["distance"] != "Cosine":
                        failures.append("embedding_index_mismatch")
            except Exception:
                failures.append("embedding_index_unavailable")
        return JSONResponse(
            {"status": "unready" if failures else "ready", "checks_failed": failures},
            status_code=503 if failures else 200,
        )

    return app


app = create_app()
