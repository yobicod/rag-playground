import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import NAMESPACE_URL, uuid4, uuid5

import pytest
from qdrant_client import models

from apps.api.chat import Chat, CitationError, Search, cited_segments, evidence_text

ROOT = Path(__file__).resolve().parents[1]


async def deltas(*parts):
    for part in parts:
        yield part


@pytest.mark.asyncio
@pytest.mark.parametrize("parts", [
    ("Call the claims desk.\n", "[", "S1]\n"),
    ("Call the claims desk. 【S1】\n",),
    ("Call the claims desk. [[", "S1", "]]\n"),
])
async def test_figure_citation_formats_emit_the_existing_client_marker(parts):
    assert [item async for item in cited_segments(deltas(*parts), {"S1"})] == [
        "Call the claims desk. [[S1]]",
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize("output", [
    "Call the claims desk. [S2]\n",
    "Call the claims desk. 【S9】\n",
    "Unrelated factual claim.\nCall the claims desk. [[S1]]\n",
    "Unrelated factual claim\n\nCall the claims desk. [[S1]]\n",
    "Call the claims desk without a citation.",
    "[S1]\n",
])
async def test_unvalidated_figure_output_is_never_emitted(output):
    with pytest.raises(CitationError):
        async for item in cited_segments(deltas(output), {"S1"}):
            pytest.fail(f"Unvalidated segment emitted: {item}")


def read_saved(path):
    return [json.loads(line) for line in (ROOT / path).read_text().splitlines()]


def local_id(name):
    return uuid5(NAMESPACE_URL, name)


def table_cases():
    saved = {row["id"]: row for row in read_saved("evaluations/results/live-observations.jsonl")}
    return [
        (label, saved[label["id"]])
        for label in read_saved("fixtures/labels.jsonl")
        if label["split"] == "held_out" and label["modality"] == "table"
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize(("label", "saved"), table_cases(), ids=[item[0]["id"] for item in table_cases()])
async def test_saved_table_misses_find_scoped_table_candidates(label, saved):
    tenant_id, index_id, private_doc = uuid4(), uuid4(), uuid4()
    search = Search(SimpleNamespace(app=SimpleNamespace(state=None)),
                    SimpleNamespace(tenant_id=tenant_id), Chat(question=label["question"]))
    dense = []
    for ordinal, source in enumerate(saved["dense"]):
        filename, _, kind = source.partition(":")
        dense.append({"id": local_id(filename), "chunk_id": local_id(f"dense:{ordinal}:{source}"),
                      "version": 3, "type": kind})
    expected_filename = label["sources"][0].split(":")[0]
    expected_doc = local_id(expected_filename)
    table_id = local_id(label["sources"][0])
    table = {"id": expected_doc, "version": 3, "chunk_id": table_id,
             "page": None, "section": expected_filename.removesuffix(".docx"),
             "extraction_method": "native", "type": "table", "content": label["expected"]}

    def hit(doc_id, chunk_id, *, version=3, tenant=tenant_id):
        return SimpleNamespace(id=str(chunk_id), score=0.8, payload={
            "tenant_id": str(tenant), "embedding_index_id": str(index_id),
            "chunk_id": str(chunk_id), "document_id": str(doc_id), "version": version,
        })

    vectors = SimpleNamespace(query_points=AsyncMock(return_value=SimpleNamespace(points=[
        hit(private_doc, uuid4()), hit(expected_doc, uuid4(), version=2),
        hit(expected_doc, uuid4(), tenant=uuid4()), hit(expected_doc, table_id),
    ])))
    search.authorized = AsyncMock(return_value={table_id: table})
    submitted = await search.expand_tables(vectors, [1.0], dense, {"id": index_id, "collection_name": "test"})

    assert submitted[0] == table and len(submitted) <= 20
    assert evidence_text(table).startswith(f"Table in {table['section']}:")
    assert label["expected"] in evidence_text(table)
    assert search.authorized.await_args.args == ({table_id: (expected_doc, 3)},)
    assert search.authorized.await_args.kwargs == {"content": True, "index": index_id}
    query = vectors.query_points.await_args.kwargs
    assert query["limit"] == 6
    required = query["query_filter"].must
    assert models.FieldCondition(key="type", match=models.MatchValue(value="table")) in required
    assert {condition.key for condition in required if isinstance(condition, models.FieldCondition)} == {
        "tenant_id", "embedding_index_id", "type",
    }
    scope = next(condition for condition in required if isinstance(condition, models.Filter))
    doc_filter = next(condition for condition in scope.should[0].must if condition.key == "document_id")
    assert str(expected_doc) in doc_filter.match.any
    assert str(private_doc) not in doc_filter.match.any
    assert len(doc_filter.match.any) <= 3


@pytest.mark.asyncio
async def test_figure_question_does_not_request_table_expansion():
    search = Search(SimpleNamespace(app=SimpleNamespace(state=None)), None,
                    Chat(question="What is step two in the claims diagram?"))
    dense = [{"id": uuid4(), "version": 1}]
    vectors = SimpleNamespace(query_points=AsyncMock())
    assert await search.expand_tables(vectors, [1.0], dense, None) is dense
    vectors.query_points.assert_not_called()
