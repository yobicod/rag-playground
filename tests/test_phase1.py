import httpx
from fastapi.testclient import TestClient

from apps.api.config import Settings
from apps.api.main import create_app


def test_health_checks_make_no_provider_calls(monkeypatch):
    settings = Settings(
        database_url="postgresql+psycopg://unused:unused@postgres/unused",
        minio_root_user="test",
        minio_root_password="test-only",
        jwt_secret="x" * 32,
    )
    hosts = []

    async def check(self, url, **kwargs):
        request = httpx.Request("GET", url)
        hosts.append(request.url.host)
        return httpx.Response(200, request=request)

    monkeypatch.setattr(httpx.AsyncClient, "get", check)
    with TestClient(create_app(settings)) as client:
        assert client.get("/health/live").json() == {"status": "live"}
        response = client.get("/health/ready")

    assert response.status_code == 503
    assert "openrouter_key_missing" in response.json()["checks_failed"]
    assert sorted(hosts) == ["minio", "qdrant"]


def test_oversized_upload_rejected_before_multipart_read():
    config = Settings(
        database_url="postgresql+psycopg://unused:unused@postgres/unused",
        minio_root_user="test", minio_root_password="test-only", jwt_secret="x" * 32,
    )
    with TestClient(create_app(config)) as client:
        response = client.post("/api/documents", headers={"Content-Length": str(30 * 1024 * 1024)})
    assert response.status_code == 413
