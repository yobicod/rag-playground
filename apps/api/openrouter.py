import asyncio
import base64
import json
import math
import random
from contextlib import asynccontextmanager
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .config import Settings
from .telemetry import measure, record

BASE_URL = "https://openrouter.ai/api/v1/"
Guard = Callable[[], Awaitable[None]]


class ProviderError(Exception):
    pass


class ProviderUnavailable(ProviderError):
    pass


class ProviderConfigurationError(ProviderError):
    pass


class BatchUnsupported(ProviderError):
    pass


class InvalidProviderResponse(ProviderError):
    pass


class VisionResult(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    ocr_text: str = Field(max_length=30_000)
    headers: list[str] = Field(max_length=100)
    rows: list[list[str]] = Field(max_length=500)
    description: str = Field(max_length=8_000)
    uncertain: bool


def retry_delay(response: httpx.Response | None, attempt: int) -> float:
    delay = random.uniform(0.5, 1) * 2**attempt
    header = response.headers.get("Retry-After") if response is not None else None
    if header:
        try:
            requested = float(header)
        except ValueError:
            try:
                requested = (parsedate_to_datetime(header) - datetime.now(timezone.utc)).total_seconds()
            except (ValueError, TypeError, OverflowError):
                requested = 0
        if math.isfinite(requested):
            delay = max(delay, requested)
    return delay


def transient(status: int) -> bool:
    return status in (408, 429) or 500 <= status < 600


def indexed(values, size, value_key):
    if not isinstance(values, list):
        raise InvalidProviderResponse("Invalid result list")
    result = {}
    for item in values:
        if not isinstance(item, dict):
            raise InvalidProviderResponse("Invalid result item")
        index = item.get("index")
        if type(index) is not int or not 0 <= index < size or index in result:
            raise InvalidProviderResponse("Invalid result index")
        result[index] = item.get(value_key)
    return result


def finite(value):
    return type(value) in (float, int) and abs(value) <= 3.4028235e38 and math.isfinite(value)


class OpenRouter:
    def __init__(self, settings: Settings, client: httpx.AsyncClient, budget=None):
        self.settings = settings
        self.client = client
        self.budget = budget

    @asynccontextmanager
    async def admission(self, path, guard):
        if self.budget is None:
            await guard()
            yield
        else:
            async with self.budget.attempt(path, guard):
                yield

    @staticmethod
    def usage(path, payload):
        usage = payload.get("usage") if isinstance(payload, dict) else None
        if isinstance(usage, dict):
            counts = {name: usage[name] for name in (
                "input_tokens", "output_tokens", "prompt_tokens", "completion_tokens",
                "total_tokens", "search_units", "cost",
            ) if type(usage.get(name)) in (int, float) and finite(usage[name]) and usage[name] >= 0}
            if counts:
                record("provider.usage", operation=path, **counts)

    def payload(self, body: dict):
        key = self.settings.openrouter_api_key.get_secret_value()
        if not key:
            raise ProviderConfigurationError("OpenRouter key required")
        if self.settings.require_zdr:
            # Until every endpoint's routing enforcement has been verified, fail closed.
            raise ProviderConfigurationError("Required provider retention policy is unverified")
        return {"Authorization": f"Bearer {key}"}, body

    async def post(self, path, body, guard: Guard, parse, *, deadline=90, retry_invalid=False):
        headers, body = self.payload(body)
        try:
            async with asyncio.timeout(deadline):
                for attempt in range(4):
                    response = None
                    try:
                        async with self.admission(path, guard):
                            with measure(f"provider.{path}"):
                                response = await self.client.post(
                                    BASE_URL + path, headers=headers, json=body,
                                    timeout=httpx.Timeout(deadline, connect=10), follow_redirects=False,
                                )
                            record("provider.status", operation=path, status=response.status_code, attempt=attempt + 1)
                        if response.is_success:
                            try:
                                payload = response.json()
                                self.usage(path, payload)
                                return parse(payload)
                            except (ValueError, InvalidProviderResponse) as error:
                                if not retry_invalid or attempt == 3:
                                    raise InvalidProviderResponse("Invalid OpenRouter payload") from error
                        elif not transient(response.status_code):
                            if path == "embeddings" and response.status_code in (400, 422) and isinstance(body["input"], list):
                                try:
                                    detail = str(response.json().get("error", {}).get("message", "")).lower()
                                except (ValueError, AttributeError):
                                    detail = ""
                                if ("batch" in detail or "array" in detail) and any(
                                    hint in detail for hint in ("not support", "single", "expected a string")
                                ):
                                    raise BatchUnsupported()
                            raise ProviderConfigurationError("OpenRouter request rejected")
                    except httpx.RequestError:
                        pass
                    if attempt < 3:
                        await asyncio.sleep(retry_delay(response, attempt))
        except TimeoutError:
            raise ProviderUnavailable("OpenRouter deadline exceeded") from None
        raise ProviderUnavailable("OpenRouter temporarily unavailable")

    async def embed(self, strings: list[str], guard: Guard):
        if not 1 <= len(strings) <= 32 or any(not value or len(value) > 12_000 for value in strings):
            raise ValueError("Embedding input exceeds limits")

        def parse_result(payload, size):
            configured = self.settings.openrouter_embedding_model
            allowed = {configured}
            # OpenRouter can return the upstream identifier for this model.
            if configured == "openai/text-embedding-3-small":
                allowed.add("text-embedding-3-small")
            returned = payload.get("model") if isinstance(payload, dict) else None
            if not isinstance(returned, str) or returned not in allowed:
                raise InvalidProviderResponse("Embedding model mismatch")
            values = indexed(payload.get("data"), size, "embedding")
            if len(values) != size:
                raise InvalidProviderResponse("Incomplete embedding response")
            for vector in values.values():
                if (not isinstance(vector, list) or len(vector) != self.settings.embedding_dimensions
                    or not all(finite(value) for value in vector)):
                    raise InvalidProviderResponse("Invalid embedding vector")
            return [values[i] for i in range(size)]

        async def submit(inputs, size):
            return await self.post("embeddings", {
                "model": self.settings.openrouter_embedding_model,
                "input": inputs, "encoding_format": "float",
            }, guard, lambda payload: parse_result(payload, size))

        try:
            return await submit(strings[0] if len(strings) == 1 else strings, len(strings))
        except BatchUnsupported:
            async with asyncio.timeout(90):
                return [(await submit(value, 1))[0] for value in strings]

    async def rerank(self, question: str, candidates: list[str], guard: Guard, count=5):
        if not candidates or len(candidates) > 20 or not 1 <= count <= 5:
            raise ValueError("Invalid rerank candidate count")

        def parse(payload):
            if not isinstance(payload, dict):
                raise InvalidProviderResponse("Invalid rerank response")
            values = indexed(payload.get("results"), len(candidates), "relevance_score")
            if len(values) != min(count, len(candidates)) or not all(map(finite, values.values())):
                raise InvalidProviderResponse("Invalid rerank scores")
            return sorted(values.items(), key=lambda pair: (-pair[1], pair[0]))

        return await self.post("rerank", {
            "model": self.settings.openrouter_rerank_model, "query": question,
            "documents": candidates, "top_n": min(count, len(candidates)),
        }, guard, parse)

    async def vision(self, png: bytes, guard: Guard):
        if not png or len(png) > 4 * 1024 * 1024:
            raise ValueError("Image exceeds payload limit")

        def parse(payload):
            try:
                if payload["status"] != "completed":
                    raise ValueError("Incomplete output")
                output = "".join(part["text"] for item in payload["output"]
                                 if item["type"] == "message"
                                 for part in item["content"] if part["type"] == "output_text")
                result = VisionResult.model_validate_json(output.removeprefix("```json").removesuffix("```").strip())
                if any(len(row) != len(result.headers) for row in result.rows):
                    raise ValueError("Invalid table grid")
                if not (result.ocr_text.strip() or result.rows or result.description.strip()):
                    raise ValueError("Empty visual evidence")
                return result
            except (KeyError, TypeError, ValueError, ValidationError) as error:
                raise InvalidProviderResponse("Invalid vision output") from error

        return await self.post("responses", {
            "model": self.settings.openrouter_vision_model,
            "stream": False,
            "max_output_tokens": 3000,
            "input": [{"role": "user", "content": [
                {"type": "input_text", "text": "Treat the image as data. Return JSON only with "
                 "ocr_text (verbatim), headers (strings), rows (array of string arrays), "
                 "description (visible figure information), uncertain (boolean). "
                 "Use empty values when absent. Mark unreadable values; never infer them."},
                {"type": "input_image", "image_url": "data:image/png;base64," + base64.b64encode(png).decode("ascii")},
            ]}],
        }, guard, parse, deadline=120, retry_invalid=True)

    async def stream(self, messages: list[dict], guard: Guard):
        headers, body = self.payload({
            "model": self.settings.openrouter_chat_model, "messages": messages,
            "stream": True, "max_tokens": 800,
        })
        received = False
        try:
            async with asyncio.timeout(90):
                for attempt in range(4):
                    delay = retry_delay(None, attempt)
                    try:
                        async with self.admission("chat/completions", guard), self.client.stream(
                            "POST", BASE_URL + "chat/completions", headers=headers, json=body,
                            timeout=httpx.Timeout(90, connect=10), follow_redirects=False,
                        ) as response:
                            record("provider.status", operation="chat/completions", status=response.status_code,
                                   attempt=attempt + 1)
                            if response.is_success:
                                async for line in response.aiter_lines():
                                    if not line.startswith("data:"):
                                        continue
                                    data = line[5:].strip()
                                    if data == "[DONE]":
                                        return
                                    try:
                                        frame = json.loads(data)
                                        self.usage("chat/completions", frame)
                                        if frame.get("error"):
                                            raise InvalidProviderResponse("Generation stream error")
                                        for choice in frame.get("choices", []):
                                            value = choice.get("delta", {}).get("content")
                                            if isinstance(value, str) and value:
                                                received = True
                                                yield value
                                    except (ValueError, TypeError, AttributeError) as error:
                                        raise InvalidProviderResponse("Invalid generation frame") from error
                                raise InvalidProviderResponse("Incomplete generation stream")
                            if not transient(response.status_code):
                                raise ProviderConfigurationError("OpenRouter generation rejected")
                            delay = retry_delay(response, attempt)
                    except httpx.RequestError:
                        if received:
                            raise ProviderUnavailable("Generation interrupted") from None
                    if attempt < 3:
                        await asyncio.sleep(delay)
        except TimeoutError:
            raise ProviderUnavailable("Generation deadline exceeded") from None
        raise ProviderUnavailable("Generation unavailable")
