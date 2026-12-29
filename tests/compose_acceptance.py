"""Smoke against a disposable Compose project. Run from the API container."""

import asyncio
import os
import time
from uuid import uuid4

import httpx
import pymupdf
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from apps.api.auth import hasher
from apps.api.config import Settings
from apps.api.database import connect


async def setup(settings, password):
    engine = connect(settings.database_url.get_secret_value())
    try:
        async with engine.begin() as conn:
            tenants = (await conn.scalars(text("""
                INSERT INTO tenants (name) VALUES (gen_random_uuid()::text), (gen_random_uuid()::text)
                RETURNING id
            """))).all()
            users = {}
            digest = hasher.hash(password)
            for name, role, tenant in [
                ("alice", "user", tenants[0]), ("bob", "user", tenants[0]),
                ("admin", "admin", tenants[0]), ("other", "user", tenants[1]),
            ]:
                email = f"{name}-{uuid4().hex}@example.test"
                user = await conn.scalar(text("""
                    INSERT INTO users (tenant_id,email,password_hash,role)
                    VALUES (:tenant,:email,:digest,:role) RETURNING id
                """), {"tenant": tenant, "email": email, "digest": digest, "role": role})
                users[name] = (email, user)
            group = await conn.scalar(text("""
                INSERT INTO groups (tenant_id,name) VALUES (:tenant,'Claims') RETURNING id
            """), {"tenant": tenants[0]})
            await conn.execute(text("""
                INSERT INTO group_members (tenant_id,group_id,user_id) VALUES (:tenant,:group,:user)
            """), {"tenant": tenants[0], "group": group, "user": users["bob"][1]})
            try:
                async with conn.begin_nested():
                    await conn.execute(text("""
                        INSERT INTO group_members (tenant_id,group_id,user_id) VALUES (:tenant,:group,:user)
                    """), {"tenant": tenants[0], "group": group, "user": users["other"][1]})
            except IntegrityError:
                print("PASS cross-tenant foreign key")
            else:
                raise AssertionError("Cross-tenant membership accepted")
            return users, group
    finally:
        await engine.dispose()


async def cleanup_status(settings, document_id):
    engine = connect(settings.database_url.get_secret_value())
    try:
        async with engine.connect() as conn:
            return await conn.scalar(text("SELECT cleanup_status FROM documents WHERE id=:id"), {"id": document_id})
    finally:
        await engine.dispose()


def main():
    config = Settings()
    password = uuid4().hex
    users, group = asyncio.run(setup(config, password))
    api = os.getenv("POLICY_TEST_HTTP", "http://127.0.0.1:8000")
    headers = {"Origin": config.web_origin}
    clients = {name: httpx.Client(base_url=api, headers=headers) for name in users}
    try:
        alice, bob, admin, other = (clients[name] for name in ("alice", "bob", "admin", "other"))
        assert alice.get("/health/live").status_code == 200
        assert alice.get("/health/ready").json()["checks_failed"] == ["openrouter_key_missing"]
        for name, client in clients.items():
            response = client.post("/api/auth/login", json={"email": users[name][0], "password": password})
            assert response.status_code == 200, (name, response.status_code, response.text)
            assert "HttpOnly" in response.headers["Set-Cookie"]
        assert alice.post("/api/auth/logout", headers={"Origin": "https://example.test"}).status_code == 403
        with pymupdf.open() as pdf:
            pdf.new_page().insert_text((72, 72), "Synthetic private marker: GLASS-FOREST-447")
            original = pdf.tobytes()
        accepted = alice.post("/api/documents", files={"file": ("private.pdf", original, "application/pdf")},
                              data={"external_processing_acknowledged": "true"})
        assert accepted.status_code == 202, accepted.text
        doc_id = accepted.json()["document_id"]
        path = f"/api/documents/{doc_id}"
        for client in (bob, admin, other):
            assert client.get("/api/documents").json()["items"] == []
            for tail in ("", "/download", f"/artifacts/{uuid4()}", "/permissions"):
                assert client.get(path + tail).status_code == 404
        assert alice.post(path + "/permissions", json={
            "principal_type": "user", "principal_id": str(users["other"][1]),
        }).status_code == 404
        targets = alice.get("/api/principals").json()
        assert users["other"][0] not in {target["label"] for target in targets}
        assert users["bob"][0] in {target["label"] for target in targets}
        for kind, principal in [("user", users["bob"][1]), ("group", group)]:
            grant = alice.post(path + "/permissions", json={
                "principal_type": kind, "principal_id": str(principal),
            })
            assert grant.status_code == 200, grant.text
            # Repeating a grant is idempotent. Readers cannot reshare or mutate it.
            repeated = alice.post(path + "/permissions", json={
                "principal_type": kind, "principal_id": str(principal),
            })
            assert repeated.json()["id"] == grant.json()["id"]
            assert len(alice.get(path + "/permissions").json()) == 1
            assert bob.get(path + "/download").content == original
            assert bob.get(path + "/permissions").status_code == 404
            assert bob.post(path + "/permissions", json={
                "principal_type": "user", "principal_id": str(users["admin"][1]),
            }).status_code == 404
            assert bob.delete(path + "/permissions/" + grant.json()["id"]).status_code == 404
            assert bob.post(path + "/retry").status_code == 404
            assert bob.delete(path).status_code == 404
            assert alice.delete(path + "/permissions/" + grant.json()["id"]).status_code == 204
            assert bob.get(path + "/download").status_code == 404
        print("PASS private upload, tenant scope, grants and revocation")
        token = bob.cookies.get("policy_session")
        assert bob.post("/api/auth/logout").status_code == 200
        bob.cookies.set("policy_session", token)
        assert bob.get("/api/me").status_code == 401
        assert bob.post("/api/auth/login", json={"email": users["bob"][0], "password": password}).status_code == 200

        async def disable_account():
            engine = connect(config.database_url.get_secret_value())
            try:
                async with engine.begin() as conn:
                    await conn.execute(text("UPDATE users SET active=false WHERE id=:id"), {"id": users["bob"][1]})
            finally:
                await engine.dispose()

        asyncio.run(disable_account())
        assert bob.get("/api/me").status_code == 401
        print("PASS CSRF, server-side logout and disabled account")
        assert alice.delete(path).status_code == 202
        assert alice.get(path + "/download").status_code == 404
        for _ in range(40):
            if asyncio.run(cleanup_status(config, doc_id)) == "COMPLETE":
                break
            time.sleep(.25)
        else:
            raise AssertionError("Cleanup did not complete in ten seconds")
        print("PASS logical deletion and asynchronous cleanup")
    finally:
        for client in clients.values():
            client.close()


if __name__ == "__main__":
    main()
