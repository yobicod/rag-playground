# Hybrid retrieval and operational audit

[Archived OpenSpec change](../openspec/changes/archive/2026-12-29-add-hybrid-retrieval-and-audit/design.md) · [Grounded retrieval spec](../openspec/specs/grounded-retrieval/spec.md) · [Demo operations spec](../openspec/specs/demo-operations/spec.md)

## Hybrid search

`HYBRID_SEARCH_ENABLED` defaults to `false`. While it is off, chat uses dense retrieval, bounded table lookup and the existing reranker. New chunks receive a PostgreSQL `simple` full-text vector at ingestion. The vector and its GIN entry share the canonical chunk lifecycle, including physical cleanup and stale-version reconciliation.

Ingestion and queries both use the pinned PyThaiNLP `newmm` dictionary. Preprocessing preserves Thai combining marks and hyphenated policy identifiers when PostgreSQL parses the terms. The lexical query uses an OR of unique terms and ranks eligible chunks by `ts_rank_cd`. Tenant, ownership or read grants, document scope, READY state, current version and active embedding index are checked before the 20-candidate limit. Reciprocal rank fusion sums `1 / (60 + rank)` for each matching chunk. The fused list then uses the existing table lookup and reranker. A lexical database failure falls back to authorized dense candidates. Evidence checks still run before reranking, generation and streaming.

Apply revisions 0004 and 0005 with hybrid disabled. Once all ingestion workers run the upgraded version, backfill older chunks in a disposable or approved target environment.

```sh
docker compose exec api python -m apps.api.backfill_lexical --batch-size 200
```

Batches lock only selected chunk rows. Multiple runs can overlap, and reruns fill rows that still lack a vector. Deleted or replaced documents are excluded from new backfill batches and from query results. Roll back retrieval by setting the flag to `false` and recreating the API. To remove the schema additions, deploy compatible readers and writers before downgrading to revision 0003.

## Operational audit

The existing tenant `admin` role can open **Operational audit** or call `GET /api/audit`. The server derives the tenant from the current session and rejects tenant overrides. The role grants audit access alongside the ordinary document ACLs. API responses are private and non-cacheable.

The view shows current ingestion and cleanup failure counts, outstanding cleanup, oldest pending deletion, longest completed cleanup in the past 24 hours, and up to 50 recent events. The past 24 hours of completed, failed and retrying ingestion and cleanup attempts produce stage counts and p95 timing. A worker that finalizes an attempt records the outcome and duration in the same transaction as the outbox update. Lease exhaustion contributes to current failure counts. The response exposes event time, action, outcome and duration. Document identifiers, actor identifiers, filenames, storage paths, text, prompts and answers stay out of the response.

## Verification

The comparison ran the same 30 synthetic labels and permissions with all three modes and a five-chunk generation budget. The held-out split has 22 cases, including 18 positive cases. The table below reports source-level metrics. Citation correctness measures citations actually emitted, and the cited-positive rate counts all positive cases, including abstentions. Thai exact-term misses are positive Thai questions with a literal policy code whose source fell outside the top five.

| Mode | Recall@5 | Candidate Recall@20 | MRR | Citation correctness | Cited positives | p95 total | Thai exact-term misses | Disclosures |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Dense | 44.4% | 55.6% | 0.444 | 100% | 16.7% | 92 ms | 5 of 9 | 0 |
| Dense + reranker | 83.3% | 88.9% | 0.696 | 100% | 50.0% | 106 ms | 1 of 9 | 0 |
| Hybrid + reranker | 83.3% | 88.9% | 0.696 | 100% | 50.0% | 162 ms | 1 of 9 | 0 |

Both reranked modes missed `TH-SYN-02:image` in the held-out top five. The mock vision response omitted policy codes from figure text. All three modes exposed zero unauthorized sources, including on the scoped private control. These measurements come from a deterministic mock provider and real PostgreSQL, Qdrant, Redis and MinIO. Live OpenRouter model quality remains unmeasured. The comparison did not support enabling hybrid by default.

Reproduce with a disposable Compose project, blank provider key and both configured budgets at zero. Mount `evaluations`, `fixtures` and `tests` read-only into the API container under `/app`. Run the commands in order on a fresh database and collection.

```sh
python -m evaluations.live --mock-comparison
EMBEDDING_DIMENSIONS=128 python -m tests.compose_p1
```

Keep the lines prefixed with `OBSERVATION ` and strip that prefix to create the comparison JSONL. From the repository root, score the result with `python -m evaluations.report fixtures/labels.jsonl observations.jsonl --comparison --split held_out`. The API integration checks cover default-off retrieval, Thai and policy-code matches, ACL filtering before the limit, revocation, stale versions and indexes, overlapping backfill and cleanup, tenant audit denial and redaction.

### Mixed mock traffic

Two fresh mock-only Compose projects ran 20 users for 45 seconds each with the same upload, chat and deletion workload.

| Retrieval mode | Requests | Chat requests | HTTP or stream failures | Chat p95 |
| --- | ---: | ---: | ---: | ---: |
| Dense + reranker | 130 | 100 | 0 | 6.0 s |
| Hybrid + reranker | 126 | 92 | 0 | 2.4 s |

An initial dense run logged three proxy connection resets. The repeated runs used the same longer keep-alive in the mock service and logged zero failures. These are individual runs with randomized traffic and machine load. Use repeated samples to compare tail latency. The bilingual fixture and authorization corpus held 103 indexed chunks after rollback and re-backfill. Stored vectors totaled 16,033 bytes and the GIN relation occupied 40,960 bytes.

The platform verification also exercised schema downgrade to revision 0003, upgrade to 0005, re-backfill, and the mobile audit layout. The P0 RAG integration suite also passed with the forced audit-write failure scoped to deletion. OpenRouter spending was $0.
