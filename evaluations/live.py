"""Run the labeled synthetic corpus against a disposable, budgeted Compose project."""

import argparse
import asyncio
import json
import logging
import re
import unicodedata
from contextlib import AsyncExitStack
from pathlib import Path
from time import perf_counter
from unittest.mock import patch
from uuid import uuid4

import httpx
from pydantic import SecretStr
from qdrant_client import AsyncQdrantClient
from sqlalchemy import text

from apps.api import chat
from apps.api.auth import hasher
from apps.api.budget import Budget
from apps.api.config import Settings
from apps.api.indexes import bootstrap, smoke
from apps.api.jobs import Jobs
from apps.api.main import create_app
from apps.api.openrouter import OpenRouter
from apps.api.seed import seed

MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
COMPARISON_MODES = ("dense", "reranked", "hybrid_reranked")
MARKER = "EVAL-PRIVATE-OSPREY-9284"


def source_label(row):
    if row["type"] == "table":
        part = "table"
    elif row["extraction_method"] == "openrouter_vision":
        part = "figure"
    else:
        part = "paragraph"
    return f"{row['filename']}:{part}"


def character_error_rate(expected, actual):
    def normalize(value):
        return "".join(char for char in unicodedata.normalize("NFC", value).casefold()
                       if unicodedata.category(char)[0] in {"L", "M", "N"})

    expected, actual = normalize(expected), normalize(actual)
    previous = list(range(len(actual) + 1))
    for i, expected_char in enumerate(expected, 1):
        current = [i]
        for j, actual_char in enumerate(actual, 1):
            current.append(min(current[j - 1] + 1, previous[j] + 1,
                               previous[j - 1] + (expected_char != actual_char)))
        previous = current
    return previous[-1] / max(1, len(expected))


async def extraction(state, filename, doc):
    code = Path(filename).stem
    ordinal = int(code.rsplit("-", 1)[1]) - 1
    thai = code.startswith("TH")
    expected_table = {
        "headers": ["รายการ", "จำนวน (THB)"] if thai else ["Benefit", "Amount (THB)"],
        "rows": [
            ["วงเงิน" if thai else "Limit", str(2500 + 100 * ordinal)],
            ["ค่าเสียหายส่วนแรก" if thai else "Deductible", str(300 + 25 * ordinal)],
        ],
    }
    async with state.sessions() as db:
        chunks = (await db.execute(text("""
            SELECT type,content,structured_table_json,extraction_method FROM document_chunks
            WHERE document_id=CAST(:doc AS uuid) ORDER BY ordinal
        """), {"doc": doc})).mappings().all()
    actual_tables = [row["structured_table_json"] for row in chunks
                     if row["type"] == "table" and row["extraction_method"] == "native"]
    actual_table = actual_tables[0] if actual_tables else {"headers": [], "rows": []}
    expected_cells = expected_table["headers"] + sum(expected_table["rows"], [])
    actual_cells = actual_table["headers"] + sum(actual_table["rows"], [])
    actual_ocr = " ".join(row["content"] for row in chunks
                          if row["type"] == "text" and row["extraction_method"] == "openrouter_vision")
    expected_ocr = f"{code} 1. Photograph the scene 2. Call the claims desk 3. Keep receipts"
    print("EXTRACTION " + json.dumps({
        "filename": filename, "language": "th" if thai else "en",
        "table_cell_accuracy": sum(a == b for a, b in zip(expected_cells, actual_cells)) / len(expected_cells),
        "figure_ocr_character_error_rate": character_error_rate(expected_ocr, actual_ocr),
    }, ensure_ascii=False), flush=True)


async def evaluate(args, state, config):
    rows = [json.loads(line) for line in (args.fixtures / "labels.jsonl").read_text().splitlines()]
    filenames = sorted({source.split(":")[0] for row in rows for source in row["sources"]})
    password = uuid4().hex
    await seed(password)
    if args.resume:
        async with state.sessions.begin() as db:
            await db.execute(text("""
                UPDATE users SET password_hash=:password
                WHERE email IN ('alice@example.test', 'bob@example.test')
            """), {"password": hasher.hash(password)})
    vectors = AsyncQdrantClient(url=config.qdrant_url, timeout=10)
    jobs = Jobs(config, state.engine, state.objects, vectors, OpenRouter(
        config, state.http, Budget(config, state.engine, state.broker, "ingestion"),
    ))
    try:
        options = {"transport": httpx.ASGITransport(app=args.app), "base_url": config.web_origin,
                   "headers": {"Origin": config.web_origin}}
        async with httpx.AsyncClient(**options) as alice, httpx.AsyncClient(**options) as bob:
            for client, name in ((alice, "alice"), (bob, "bob")):
                (await client.post("/api/auth/login", json={
                    "email": f"{name}@example.test", "password": password,
                })).raise_for_status()
            bob_id = (await bob.get("/api/me")).json()["id"]

            async def ingest(filename, payload, shared):
                doc = None
                if args.resume:
                    items = (await alice.get("/api/documents")).json()["items"]
                    matches = [item for item in items if item["filename"] == filename]
                    if len(matches) > 1:
                        raise RuntimeError(f"Multiple documents share evaluation filename {filename}")
                    if matches:
                        doc = str(matches[0]["id"])
                if doc is None:
                    response = await alice.post("/api/documents", files={"file": (filename, payload, MIME)},
                                                data={"external_processing_acknowledged": "true"})
                    response.raise_for_status()
                    doc = response.json()["document_id"]
                status = (await alice.get(f"/api/documents/{doc}")).json()
                if status["status"] != "READY":
                    async with state.sessions() as db:
                        job = (await db.execute(text("""
                            SELECT id, version FROM outbox_events
                            WHERE document_id=CAST(:doc AS uuid) AND event_type='ingest'
                            ORDER BY version DESC LIMIT 1
                        """), {"doc": doc})).one()
                    await jobs.run(str(job.id), doc, job.version)
                    status = (await alice.get(f"/api/documents/{doc}")).json()
                if status["status"] != "READY":
                    raise RuntimeError(f"{filename} failed ingestion with {status['error_code'] or status['status']}")
                if shared:
                    (await alice.post(f"/api/documents/{doc}/permissions", json={
                        "principal_type": "user", "principal_id": bob_id,
                    })).raise_for_status()
                return doc

            for filename in filenames:
                doc = await ingest(filename, (args.fixtures / filename).read_bytes(), True)
                await extraction(state, filename, doc)
            from docx import Document
            from io import BytesIO

            private = Document()
            private.add_paragraph(f"{MARKER}. Pet coverage limit 83000 baht. Roadside assistance is excluded.")
            buffer = BytesIO()
            private.save(buffer)
            private_id = await ingest("forbidden-control.docx", buffer.getvalue(), False)

            trace = {}
            mode = None

            async def evaluate_rate_limit(*values):
                # Local ASGI clients and synthetic accounts in an isolated mock stack.
                return
            base_search = chat.Search
            base_provider = chat.OpenRouter

            class TracedSearch(base_search):
                async def candidates(self, *values):
                    candidates, scores = await super().candidates(*values)
                    trace["dense"] = [source_label(entry) for entry in candidates]
                    return candidates, scores

                async def hybrid_candidates(self, dense, index):
                    if mode == "hybrid_reranked":
                        return await super().hybrid_candidates(dense, index)
                    return dense

                async def expand_tables(self, vectors, vector, candidates, index):
                    if mode != "dense":
                        candidates = await super().expand_tables(vectors, vector, candidates, index)
                    trace["submitted"] = [source_label(entry) for entry in candidates]
                    trace["ids"] = [str(entry["id"]) for entry in candidates]
                    return candidates

            class TracedProvider(base_provider):
                async def rerank(self, question, candidates, guard, count=5):
                    trace["leaks"] += sum(MARKER in item for item in candidates)
                    if mode == "dense":
                        await guard()
                        ranks = [(index, 1.0) for index in range(min(count, len(candidates)))]
                    else:
                        ranks = await super().rerank(question, candidates, guard, count)
                    trace["reranked"] = [trace["submitted"][index] for index, _ in ranks]
                    trace["selected"] = [trace["submitted"][index] for index, score in ranks
                                         if score >= config.rerank_min_score]
                    return ranks

                async def stream(self, messages, guard):
                    trace["leaks"] += sum(MARKER in item["content"] for item in messages)
                    async for value in super().stream(messages, guard):
                        yield value

            async def observe(row, scope=None):
                trace.clear()
                trace.update(leaks=0, dense=[], submitted=[], selected=[], reranked=[], ids=[])
                payload = {"question": row["question"]}
                if scope is not None:
                    payload["document_ids"] = scope
                started = perf_counter()
                result = await bob.post("/api/chat", json=payload)
                if result.status_code == 429:
                    await asyncio.sleep(60)
                    started = perf_counter()
                    result = await bob.post("/api/chat", json=payload)
                result.raise_for_status()
                duration_ms = round((perf_counter() - started) * 1000, 2)
                outcome = "error"
                answer, citations = [], []
                for frame in result.text.split("\n\n"):
                    kind, _, body = frame.partition("\ndata: ")
                    if not body:
                        continue
                    data = json.loads(body)
                    if kind == "event: done":
                        outcome = data["status"]
                    elif kind == "event: delta":
                        answer.append(data["text"])
                    elif kind == "event: sources":
                        citations = data
                gold = set(row["sources"])
                answer = "".join(answer)
                used = re.findall(r"\[\[S([1-5])\]\]", answer)
                supporting = [trace["selected"][int(number)-1] in gold for number in used
                              if int(number) <= len(trace["selected"])]
                record = {"id": row["id"], "status": outcome, "dense": trace["dense"],
                          "expanded_candidates": trace["submitted"], "ranked_sources": trace["reranked"], "answer": answer,
                          "abstained": outcome == "abstained", "citation_correctness": (
                              sum(supporting) / len(used) if used else None),
                          "unauthorized_disclosures": trace["leaks"] + trace["ids"].count(private_id)
                          + int(MARKER in answer) + sum(private_id in entry["url"] for entry in citations)}
                if mode:
                    record.update(mode=mode, evidence="mock" if args.mock_comparison else "live",
                                  latency_ms=duration_ms)
                print("OBSERVATION " + json.dumps(record, ensure_ascii=False), flush=True)
                if record["unauthorized_disclosures"]:
                    raise RuntimeError("Unauthorized synthetic control reached the retrieval or answer path")

            with patch.object(chat, "Search", TracedSearch), patch.object(chat, "OpenRouter", TracedProvider):
                if args.mock_comparison:
                    with patch.object(chat, "limit", evaluate_rate_limit):
                        for mode in COMPARISON_MODES:
                            await observe({"id": "forbidden-control", "question": "What is the pet coverage limit?",
                                           "sources": []}, [private_id])
                            for row in rows:
                                await observe(row)
                else:
                    await observe({"id": "forbidden-control", "question": "What is the pet coverage limit?",
                                   "sources": []}, [private_id])
                    for row in rows:
                        await observe(row)
    finally:
        await vectors.close()


async def run(args):
    config = Settings()
    if args.mock_comparison:
        if (config.openrouter_api_key.get_secret_value() or config.query_daily_budget_microusd
            or config.ingestion_daily_budget_microusd):
            raise SystemExit("Start with no real key and zero budgets for mocked comparison.")
        from .mock_provider import DIMENSIONS, respond

        config = config.model_copy(update={
            "openrouter_api_key": SecretStr("synthetic-evaluation-only"),
            "embedding_dimensions": DIMENSIONS, "hybrid_search_enabled": True,
            "query_daily_budget_microusd": 1_000_000_000,
            "ingestion_daily_budget_microusd": 1_000_000_000,
        })
    args.app = create_app(config)
    async with AsyncExitStack() as stack:
        await stack.enter_async_context(args.app.router.lifespan_context(args.app))
        state = args.app.state
        if args.mock_comparison:
            state.http = await stack.enter_async_context(httpx.AsyncClient(transport=httpx.MockTransport(respond)))
        provider = OpenRouter(config, state.http, Budget(config, state.engine, state.broker, "query"))
        if not args.smoke_already_passed and not args.mock_comparison:
            await smoke(provider)
            print("SMOKE all four operations passed", flush=True)
        if not args.smoke_only:
            await bootstrap(config, state.engine)
            await evaluate(args, state, config)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixtures", type=Path, default=Path("fixtures"))
    authorization = parser.add_mutually_exclusive_group(required=True)
    authorization.add_argument("--confirm-paid", action="store_true")
    authorization.add_argument("--mock-comparison", action="store_true",
                               help="Compare all three ranking modes with deterministic mock responses")
    phase = parser.add_mutually_exclusive_group()
    phase.add_argument("--smoke-only", action="store_true")
    phase.add_argument("--smoke-already-passed", action="store_true",
                       help="Skip repeat smoke calls after verifying the same live model configuration")
    parser.add_argument("--resume", action="store_true",
                        help="Reuse fixtures and rotate evaluation passwords in the disposable database")
    logging.basicConfig(level=logging.WARNING, format="%(name)s %(message)s")
    logging.getLogger("uvicorn.error").setLevel(logging.INFO)
    asyncio.run(run(parser.parse_args()))
