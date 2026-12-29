import json

import httpx
import pytest

from apps.api.config import Settings
from apps.api.openrouter import InvalidProviderResponse, OpenRouter, ProviderConfigurationError


def settings(**kwargs):
    return Settings(
        database_url="postgresql+psycopg://unused:unused@postgres/unused",
        minio_root_user="test", minio_root_password="test-only", jwt_secret="x" * 32,
        embedding_dimensions=2, **kwargs,
    )


@pytest.mark.asyncio
async def test_adapter_contract_every_operation():
    config = settings(openrouter_api_key="synthetic")
    seen = []
    guards = []

    async def guard():
        guards.append(True)

    def mock(request):
        assert request.url.host == "openrouter.ai"
        assert request.headers["Authorization"] == "Bearer synthetic"
        seen.append(request.url.path)
        assert len(guards) == len(seen)
        body = json.loads(request.content)
        match request.url.path:
            case "/api/v1/embeddings":
                assert body["input"] == ["first", "second"] and body["encoding_format"] == "float"
                return httpx.Response(200, json={
                    "model": config.openrouter_embedding_model, "data": [
                        {"index": 1, "embedding": [2, 1]}, {"index": 0, "embedding": [1, 2]},
                    ],
                })
            case "/api/v1/rerank":
                assert body["documents"] == ["allowed"]
                return httpx.Response(200, json={"results": [
                    {"index": 0, "relevance_score": .9, "document": "never trusted"},
                ]})
            case "/api/v1/responses":
                assert body["input"][0]["content"][1]["image_url"] == "data:image/png;base64,cG5n"
                return httpx.Response(200, json={"status": "completed", "output": [
                    {"type": "message", "content": [{"type": "output_text", "text": json.dumps({
                        "ocr_text": "Allowance", "headers": [], "rows": [],
                        "description": "", "uncertain": True,
                    })}]},
                ]})
            case "/api/v1/chat/completions":
                assert body["stream"] and "tools" not in body
                return httpx.Response(200, text=(
                    'data: {"choices":[{"delta":{"reasoning":"hidden","content":"Allowed"}}]}\n\n'
                    'data: {"choices":[],"usage":{"total_tokens":8}}\n\n'
                    'data: [DONE]\n\n'
                ))
            case _:
                pytest.fail("Unexpected provider path")

    async with httpx.AsyncClient(transport=httpx.MockTransport(mock)) as client:
        provider = OpenRouter(config, client)
        assert await provider.embed(["first", "second"], guard) == [[1, 2], [2, 1]]
        assert await provider.rerank("question", ["allowed"], guard) == [(0, .9)]
        assert (await provider.vision(b"png", guard)).uncertain
        assert [value async for value in provider.stream([], guard)] == ["Allowed"]
    assert len(seen) == 4


@pytest.mark.asyncio
async def test_invalid_ranks_and_embeddings_fail():
    def mock(request):
        if request.url.path.endswith("rerank"):
            return httpx.Response(200, json={"results": [{"index": -1, "relevance_score": .9}]})
        return httpx.Response(200, json={"model": "wrong", "data": []})

    async def guard():
        pass

    async with httpx.AsyncClient(transport=httpx.MockTransport(mock)) as client:
        provider = OpenRouter(settings(openrouter_api_key="synthetic"), client)
        with pytest.raises(InvalidProviderResponse):
            await provider.embed(["value"], guard)
        with pytest.raises(InvalidProviderResponse):
            await provider.rerank("question", ["candidate"], guard)


@pytest.mark.asyncio
@pytest.mark.parametrize("config", [settings(), settings(openrouter_api_key="synthetic", require_zdr=True)])
async def test_unverified_configuration_never_sends(config):
    async def guard():
        pytest.fail("Unexpected outbound attempt")

    async with httpx.AsyncClient() as client:
        with pytest.raises(ProviderConfigurationError):
            await OpenRouter(config, client).embed(["value"], guard)


@pytest.mark.asyncio
async def test_batch_fallback_only_on_explicit_rejection():
    calls = []

    def mock(request):
        body = json.loads(request.content)
        calls.append(body["input"])
        if isinstance(body["input"], list):
            return httpx.Response(422, json={"error": {"message": "Batch inputs are not supported"}})
        return httpx.Response(200, json={"model": body["model"], "data": [{"index": 0, "embedding": [1, 2]}]})

    async def guard():
        pass

    async with httpx.AsyncClient(transport=httpx.MockTransport(mock)) as client:
        instance = OpenRouter(settings(openrouter_api_key="test"), client)
        assert await instance.embed(["one", "two"], guard) == [[1, 2], [1, 2]]
    assert calls == [["one", "two"], "one", "two"]


@pytest.mark.asyncio
async def test_provider_retry_rechecks_authority_and_no_partial_retry(monkeypatch):
    from apps.api import openrouter

    delays = []
    calls = []
    guards = []

    async def no_sleep(duration):
        delays.append(duration)

    monkeypatch.setattr(openrouter.asyncio, "sleep", no_sleep)

    async def guard():
        guards.append(True)

    def mock(request):
        calls.append(request.url.path)
        if request.url.path.endswith("rerank"):
            return httpx.Response(429, headers={"Retry-After": "2"})
        return httpx.Response(200, text='data: {"choices":[{"delta":{"content":"first"}}]}\n\n')

    async with httpx.AsyncClient(transport=httpx.MockTransport(mock)) as client:
        provider = OpenRouter(settings(openrouter_api_key="synthetic"), client)
        with pytest.raises(openrouter.ProviderUnavailable):
            await provider.rerank("question", ["allowed"], guard)
        assert len(calls) == len(guards) == 4 and all(delay >= 2 for delay in delays)
        received = []
        with pytest.raises(InvalidProviderResponse):
            async for value in provider.stream([], guard):
                received.append(value)
        assert received == ["first"] and len(calls) == 5


@pytest.mark.asyncio
async def test_invalid_ocr_is_retried_with_a_fresh_guard(monkeypatch):
    from apps.api import openrouter

    attempts = []

    async def no_sleep(_):
        pass

    async def guard():
        attempts.append("guard")

    def mock(_):
        attempts.append("request")
        return httpx.Response(200, json={"status": "completed", "output": [
            {"type": "message", "content": [{"type": "output_text", "text": "not JSON"}]},
        ]})

    monkeypatch.setattr(openrouter.asyncio, "sleep", no_sleep)
    async with httpx.AsyncClient(transport=httpx.MockTransport(mock)) as client:
        provider = OpenRouter(settings(openrouter_api_key="synthetic"), client)
        with pytest.raises(InvalidProviderResponse):
            await provider.vision(b"png", guard)
    assert attempts == ["guard", "request"] * 4


@pytest.mark.asyncio
async def test_verified_upstream_embedding_alias_is_scoped_to_configured_model():
    async def guard():
        pass

    def mock(_):
        return httpx.Response(200, json={
            "model": "text-embedding-3-small",
            "data": [{"index": 0, "embedding": [1, 2]}],
        })

    matching = settings(openrouter_api_key="synthetic")
    different = matching.model_copy(update={"openrouter_embedding_model": "other/text-embedding-3-small"})
    async with httpx.AsyncClient(transport=httpx.MockTransport(mock)) as client:
        assert await OpenRouter(matching, client).embed(["one"], guard) == [[1, 2]]
        with pytest.raises(InvalidProviderResponse):
            await OpenRouter(different, client).embed(["one"], guard)


@pytest.mark.asyncio
@pytest.mark.parametrize("operation", ["embed", "rerank"])
@pytest.mark.parametrize("fault", ["missing", "duplicate", "boolean_index", "out_of_range", "nonfinite", "boolean_value"])
async def test_invalid_provider_batch_is_rejected_as_a_whole(operation, fault):
    config = settings(openrouter_api_key="synthetic")
    index = {"duplicate": 0, "boolean_index": True, "out_of_range": 2}.get(fault, 1)
    value = {"nonfinite": float("inf"), "boolean_value": True}.get(fault, .9)
    entries = [
        {"index": 0, "embedding": [1, 0], "relevance_score": .8},
        {"index": index, "embedding": [0, value], "relevance_score": value},
    ]
    if fault == "missing":
        entries.pop()
    payload = ({"model": config.openrouter_embedding_model, "data": entries}
               if operation == "embed" else {"results": entries})

    async def guard():
        pass

    def mock(request):
        return httpx.Response(200, content=json.dumps(payload))

    async with httpx.AsyncClient(transport=httpx.MockTransport(mock)) as client:
        provider = OpenRouter(config, client)
        with pytest.raises(InvalidProviderResponse):
            if operation == "embed":
                await provider.embed(["a", "b"], guard)
            else:
                await provider.rerank("question", ["a", "b"], guard)
