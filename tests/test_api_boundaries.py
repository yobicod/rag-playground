"""Exercise request guards through the real router, before any storage or inference."""

from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from redis.exceptions import RedisError

from apps.api.auth import Identity, identity
from apps.api.main import create_app

ORIGIN = "http://localhost:3019"
DOCUMENT = f"/api/documents/{uuid4()}"
GRANTS = DOCUMENT + "/permissions"
MUTATIONS = [
    ("POST", "/api/documents"), ("DELETE", DOCUMENT), ("POST", DOCUMENT + "/retry"),
    ("POST", GRANTS), ("DELETE", GRANTS + "/" + str(uuid4())), ("POST", "/api/chat"),
]
READS = [
    "/api/me", "/api/documents", DOCUMENT, DOCUMENT + "/download",
    DOCUMENT + "/artifacts/" + str(uuid4()), GRANTS, "/api/principals", "/api/audit",
]


@pytest.fixture
def client():
    app = create_app()
    app.state.settings = SimpleNamespace(web_origin=ORIGIN, jwt_secret=SecretStr(uuid4().hex))
    # No lifespan or backend clients. Reaching a store is a test failure.
    return TestClient(app)


@pytest.mark.parametrize("method,path", MUTATIONS + [("GET", path) for path in READS])
def test_missing_session(client, method, path):
    response = client.request(method, path, headers={"Origin": ORIGIN})
    assert response.status_code == 401
    assert response.json() == {"detail": "Authentication required"}


@pytest.mark.parametrize("method,path", MUTATIONS + [("POST", "/api/auth/login"), ("POST", "/api/auth/logout")])
def test_mutations_require_exact_origin(client, method, path):
    for headers in ({}, {"Origin": ORIGIN + ".example.test"}, {"Origin": "null"}):
        response = client.request(method, path, headers=headers)
        assert response.status_code == 403
        assert response.json() == {"detail": "Invalid request origin"}


@pytest.mark.parametrize("body", [
    {"question": "   "}, {"question": "x" * 2001},
    {"question": "test", "document_ids": ["invalid"]},
    {"question": "test", "document_ids": [str(uuid4())] * 201},
])
def test_invalid_query_is_redacted(client, body):
    client.app.dependency_overrides[identity] = lambda: Identity(uuid4(), uuid4(), "u@example.test", "user")
    response = client.post("/api/chat", headers={"Origin": ORIGIN}, json=body)
    assert response.status_code == 422
    assert response.json() == {"detail": "Invalid request fields"}


@pytest.mark.parametrize("endpoint,count", [("chat", 21), ("auth/login", 61)])
@pytest.mark.parametrize("outage", [False, True])
def test_rate_limits_fail_closed(client, endpoint, count, outage):
    client.app.dependency_overrides[identity] = lambda: Identity(uuid4(), uuid4(), "u@example.test", "user")
    broker = client.app.state.broker = AsyncMock()
    broker.eval.return_value = count
    if outage:
        broker.eval.side_effect = RedisError("private details")
    body = {"question": "test"} if endpoint == "chat" else {"email": "u@example.test", "password": uuid4().hex}
    response = client.post("/api/" + endpoint, headers={"Origin": ORIGIN}, json=body)
    assert response.status_code == (503 if outage else 429)
    assert "private details" not in response.text
    broker.eval.assert_awaited_once()
