"""Explicit smoke and index setup for synthetic content."""

import argparse
import asyncio
import io

import httpx
from PIL import Image, ImageDraw
from qdrant_client import AsyncQdrantClient, models
from redis.asyncio import Redis
from sqlalchemy import text

from .budget import Budget
from .config import Settings
from .database import connect
from .openrouter import OpenRouter, ProviderError


async def configure_collection(vectors, name, dimension):
    if not await vectors.collection_exists(name):
        await vectors.create_collection(name, vectors_config=models.VectorParams(
            size=dimension, distance=models.Distance.COSINE,
        ))
    for field in ("tenant_id", "document_id", "embedding_index_id"):
        await vectors.create_payload_index(name, field, models.PayloadSchemaType.KEYWORD, wait=True)
    await vectors.create_payload_index(name, "version", models.PayloadSchemaType.INTEGER, wait=True)


async def smoke(provider):
    async def synthetic_only():
        return None

    first, second = await provider.embed(["Synthetic collision coverage", "Synthetic travel exclusions"], synthetic_only)
    if first == second:
        raise ProviderError("Embedding differentiation smoke failed")
    ranks = await provider.rerank("Collision coverage", ["Synthetic collision coverage", "Synthetic travel exclusions"],
                                  synthetic_only)
    if ranks[0][0] != 0:
        raise ProviderError("Unexpected smoke ranking")
    image = Image.new("RGB", (640, 160), "white")
    ImageDraw.Draw(image).text((24, 48), "SYNTHETIC LIMIT 2500", fill="black", font_size=36)
    data = io.BytesIO()
    image.save(data, format="PNG")
    result = await provider.vision(data.getvalue(), synthetic_only)
    if "2500" not in result.ocr_text.replace(",", ""):
        raise ProviderError("Vision smoke did not recover synthetic amount")
    output = [chunk async for chunk in provider.stream(
        [{"role": "user", "content": "Reply with the word READY."}], synthetic_only,
    )]
    if "ready" not in "".join(output).lower():
        raise ProviderError("Generation smoke did not complete")


async def bootstrap(config, engine):
    vectors = AsyncQdrantClient(url=config.qdrant_url, timeout=10)
    try:
        name = "policy_chunks_initial"
        await configure_collection(vectors, name, config.embedding_dimensions)
        async with engine.begin() as conn:
            active = (await conn.execute(text("""
                SELECT model_id, dimension, collection_name FROM embedding_indexes WHERE status='ACTIVE'
            """))).mappings().one_or_none()
            if active:
                if (active["model_id"], active["dimension"]) != (config.openrouter_embedding_model,
                                                                 config.embedding_dimensions):
                    raise ProviderError("Use the controlled rebuild for a model change")
                return
            await conn.execute(text("""
                INSERT INTO embedding_indexes (model_id, dimension, distance_metric, collection_name, status)
                VALUES (:model,:dim,'cosine',:name,'ACTIVE')
            """), {"model": config.openrouter_embedding_model, "dim": config.embedding_dimensions, "name": name})
    finally:
        await vectors.close()


async def run(confirm, create, rebuild_index):
    config = Settings()
    if not config.openrouter_api_key.get_secret_value():
        raise SystemExit("Set OPENROUTER_API_KEY before running the live smoke test.")
    if not confirm:
        raise SystemExit("Use --confirm-paid after reviewing the provider prices and query budget.")
    engine = connect(config.database_url.get_secret_value())
    try:
        async with (
            Redis.from_url(config.redis_url, socket_timeout=3) as broker,
            httpx.AsyncClient(trust_env=False) as client,
        ):
            provider = OpenRouter(config, client, Budget(config, engine, broker, "query"))
            await smoke(provider)
            if rebuild_index:
                from .reindex import rebuild
                await rebuild(config, engine, provider)
                print("Rebuilt index verified and activated.")
        print("All four synthetic OpenRouter operations completed successfully.")
        if create:
            await bootstrap(config, engine)
            print("Initial index available.")
    except ProviderError:
        raise SystemExit("OpenRouter smoke or index configuration failed. Check model, quota and budget settings.") from None
    finally:
        await engine.dispose()


async def discard_staging():
    config = Settings()
    engine = connect(config.database_url.get_secret_value())
    try:
        async with engine.begin() as conn:
            result = await conn.execute(text("""
                UPDATE embedding_indexes SET status='RETIRED' WHERE status='STAGING'
            """))
            print(f"Retired {result.rowcount} staged generation(s).")
    finally:
        await engine.dispose()


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--confirm-paid", action="store_true")
    action = cli.add_mutually_exclusive_group()
    action.add_argument("--create-index", action="store_true")
    action.add_argument("--rebuild-index", action="store_true")
    action.add_argument("--discard-staging", action="store_true", help="Run only after a failed rebuild has exited")
    args = cli.parse_args()
    if args.discard_staging:
        asyncio.run(discard_staging())
    else:
        asyncio.run(run(args.confirm_paid, args.create_index, args.rebuild_index))


if __name__ == "__main__":
    main()
