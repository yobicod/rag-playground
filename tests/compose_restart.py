"""Create a pending cleanup and verify durability after broker or stack restart."""

import argparse
import asyncio
import os
from uuid import uuid4

import httpx
import pymupdf
from qdrant_client import AsyncQdrantClient
from sqlalchemy import text

from apps.api.config import Settings
from apps.api.database import connect


async def verify(settings, surviving, deleted):
    engine = connect(settings.database_url.get_secret_value())
    vectors = AsyncQdrantClient(url=settings.qdrant_url, timeout=8)
    try:
        for _ in range(100):
            async with engine.connect() as conn:
                row = (await conn.execute(text("""
                    SELECT status,cleanup_status,storage_key FROM documents WHERE id=:id
                """), {"id": deleted})).one()
                key = await conn.scalar(text("SELECT storage_key FROM documents WHERE id=:id"), {"id": surviving})
                active = await conn.scalar(text("SELECT collection_name FROM embedding_indexes WHERE status='ACTIVE'"))
                if row.cleanup_status == "COMPLETE":
                    assert row.status == "DELETED" and row.storage_key is None and key
                    if active:
                        assert await vectors.collection_exists(active)
                    return
            await asyncio.sleep(.25)
        raise AssertionError("Durable cleanup did not converge")
    finally:
        await vectors.close()
        await engine.dispose()


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=["prepare", "verify"])
    cli.add_argument("ids", nargs="*")
    args = cli.parse_args()
    settings = Settings()
    password = os.environ["POLICY_BROWSER_PASSWORD"]
    headers = {"Origin": settings.web_origin}
    with (
        httpx.Client(base_url="http://127.0.0.1:8000", headers=headers) as owner,
        httpx.Client(base_url="http://127.0.0.1:8000", headers=headers) as reader,
    ):
        for client, name in ((owner, "alice"), (reader, "bob")):
            client.post("/api/auth/login", json={
                "email": f"{name}@example.test", "password": password,
            }).raise_for_status()
        if args.mode == "verify":
            surviving, deleted = args.ids
            asyncio.run(verify(settings, surviving, deleted))
            assert reader.get(f"/api/documents/{surviving}/download").content.startswith(b"%PDF")
            assert owner.get(f"/api/documents/{deleted}/download").status_code == 404
            print("PASS persisted grant and file, vector collection and replayed cleanup after restart")
            return
        with pymupdf.open() as pdf:
            pdf.new_page().insert_text((50, 50), "Synthetic recovery test. No external processing is exercised.")
            original = pdf.tobytes()

        def upload():
            result = owner.post("/api/documents", data={"external_processing_acknowledged": "true"},
                                files={"file": (f"{uuid4()}.pdf", original, "application/pdf")})
            result.raise_for_status()
            return result.json()["document_id"]

        surviving, deleted = upload(), upload()
        user_id = reader.get("/api/me").json()["id"]
        owner.post(f"/api/documents/{surviving}/permissions", json={
            "principal_type": "user", "principal_id": user_id,
        }).raise_for_status()
        owner.delete(f"/api/documents/{deleted}").raise_for_status()
        print(surviving, deleted)


if __name__ == "__main__":
    main()
