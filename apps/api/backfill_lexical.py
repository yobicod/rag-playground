"""Backfill missing lexical terms in bounded transactions with hybrid search off."""

import argparse
import asyncio

from sqlalchemy import text

from .config import Settings
from .database import connect
from .lexical import index_text


async def backfill(engine, batch_size):
    count = 0
    after = None
    while True:
        async with engine.begin() as db:
            rows = (await db.execute(text("""
                SELECT c.id, c.content FROM document_chunks c
                JOIN documents d ON d.id=c.document_id AND d.version=c.version
                WHERE d.status <> 'DELETED' AND c.search_vector IS NULL
                    AND (CAST(:after AS uuid) IS NULL OR c.id > :after)
                ORDER BY c.id LIMIT :batch FOR UPDATE OF c
            """), {"after": after, "batch": batch_size})).all()
            if not rows:
                return count
            await db.execute(text("""
                UPDATE document_chunks SET search_vector=to_tsvector('simple', :terms)
                WHERE id=:id AND search_vector IS NULL
            """), [{"id": row.id, "terms": index_text(row.content)} for row in rows])
        after = rows[-1].id
        count += len(rows)


async def run(batch_size):
    config = Settings()
    if config.hybrid_search_enabled:
        raise SystemExit("Disable hybrid search before backfilling.")
    engine = connect(config.database_url.get_secret_value())
    try:
        print(f"Indexed chunks: {await backfill(engine, batch_size)}")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch-size", type=int, default=200)
    args = parser.parse_args()
    if not 1 <= args.batch_size <= 1000:
        parser.error("--batch-size must be between 1 and 1000")
    asyncio.run(run(args.batch_size))
