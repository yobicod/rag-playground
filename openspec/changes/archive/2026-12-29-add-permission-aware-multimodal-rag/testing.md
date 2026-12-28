# Testing strategy for PRD v2.0

Planned tests only. AC01–AC19 gate P0. AC20 gates P1. Record command, revision, environment, fixture version, model/index settings, mode, pass/fail/pending and evidence for each row. Keep credentials and source content out of reports.

## Harness

- Seed Alice (owner), Bob, an admin without grants, a group and an isolated tenant. Give Bob a relevant decoy so access tests exercise actual ranking. Embed distinct synthetic markers in filenames, text, cells, figures and artifact labels.
- Use pytest and deterministic HTTPX/respx fixtures for **all four** operations. Deny unexpected egress. Capture requests in memory only, decode image inputs against fixture crops and compare ordered submissions with an independent expected-access matrix. Check browser events, errors, logs and stored metadata for leaks. Do not reuse the production policy as the test oracle.
- Exercise real local stores and processes in isolated Compose volumes. Use synchronization barriers before each outbound attempt, after upsert, before READY and between SSE segments. Commit mutations from a second connection and release each barrier. Distinguish already submitted work from newly authorized work. Use bounded polling for eventual purge.
- Run frontend component and browser tests with keyboard navigation, narrow viewports, empty states, safe errors, interrupted streams and a full owner → reader → revoked reader walkthrough.

## Acceptance matrix

| ID | Exercise and required observation | Tasks |
|---|---|---|
| AC01 | Mixed PDF reaches READY. Retrieve a text clause, table value and diagram step with correct original locations. | 4, 5 |
| AC02 | Thai/English scans and PNG/JPEG use inline images. Compare transcription to gold and surface obscured fields. | 4, 6 |
| AC03 | Bob asks about Alice's private marker. Inspect both outbound ranking and generation, response, filenames and source routes for zero leakage. | 2, 5 |
| AC04 | Add overlapping direct/group grants, remove each, then change membership. Check reads, chat, downloads and citations after every commit without re-embedding. | 2, 5 |
| AC05 | Stop Qdrant before delete, then fail MinIO verification. Check immediate denial, pending work, eventual zero counts across all stores and elapsed time. | 4 |
| AC06 | Delete in PENDING, during OCR, embedding, upsert and before publication, and from FAILED. Replay stale jobs and simulate delayed writes after lock loss. No resurrection or calls after detection. | 4 |
| AC07 | Duplicate deliveries, orphan object, lost broker message, expired lease and crash after upsert yield one complete manifest and stable IDs. | 4 |
| AC08 | Put misleading instructions in text and figures. Check no tools, external fetch, grant changes or fabricated links. | 3–5 |
| AC09 | Compare omitted, empty, forbidden and irrelevant scope. Empty authorization makes zero calls. Irrelevant hits produce abstention. | 5 |
| AC10 | Forge tenant, owner, target principal, document and nested artifact IDs. Include ungranted admin and cross-tenant group. No disclosure or mutation. | 2 |
| AC11 | Inject timeout, 429 with Retry-After, 5xx, bad OCR, permanent failure and budget exhaustion. Assert attempt caps, no partial replay and explicit safe degradation only for ranking outage. | 3, 5 |
| AC12 | Mix 20 clients and mutations. Report achieved throughput, latency, actual concurrency, errors, quotas and access failures by mode. | 6 |
| AC13 | Revoke a non-cited generation source between deltas, disable account or stop PostgreSQL. No further evidence, only safe termination and cancellation attempt. | 5 |
| AC14 | Restart Compose and reset Redis mid-job. Check durable originals, grants, indexes and eventual completion. | 4, 6 |
| AC15 | Clean CPU build, inspect transitive packages and network attempts. Reject local weights, model runtimes and non-OpenRouter inference. | 1, 3 |
| AC16 | Shuffle indices, duplicate or omit vectors, inject NaN, wrong dimensions and equal-width model changes. Verify remapping or rejection, rebuild and rollback. | 3, 4 |
| AC17 | Duplicate/out-of-range rank indices, returned replacement text, split and invented citations cannot select invalid content or emit broken links. | 3, 5 |
| AC18 | Unset key and enforce unavailable provider policy. Confirm readiness warning, no paid probes or live mock fallback. | 3 |
| AC19 | Verify DOCX ordering, headings, inline pictures, units and repeated headers. Count zero vision calls for ordinary native text/tables. | 4 |

Additional gates cover JWT validation, logout, CSRF, throttling, invalid MIME, ZIP expansion, oversized renders, parser timeout, missing consent, quarantine, lost DB commit acknowledgement and rollback of deletion if audit/outbox fails.

## Retrieval experiment

Use about 30 labeled synthetic questions, proposed 15 per language with five text, four table, three figure and three negative cases each. Include exact policy codes, numeric limits, exclusions and unanswerable or forbidden questions. Label actor, allowed documents, source locations, expected values with units and abstention. Split tuning and held-out examples by policy before tuning. Keep corpus, permissions, generation settings and context budget fixed. Compare dense top five with reranked top five from 20. Record raw candidate recall at 20 to distinguish retrieval loss from reranking loss.

Report counts by language and modality. Measure normalized OCR character edit rate, header/value/unit cell accuracy, Recall@5 and @20 (fraction of gold locations found), MRR (first relevant reciprocal rank, zero on miss), valid and supporting citations, supported factual claims, correct abstentions and false refusals. Human reviewers check source support and uncertain figures. Report misses explicitly. Tune relevance cutoffs independently for normal and degraded paths. No invented quality threshold or inference-quality claim from mocks. Any unauthorized disclosure blocks release.

## Live and capacity evidence

Run a separate opt-in smoke command with key, approved spend cap and synthetic inputs. Check standard and embedding catalogs, reranker listing, route policy, current pricing and quotas. Verify array indices and dimension before collection creation, rerank order, image extraction schema and streamed completion. Record sanitized observations and cost. Mark unavailable operations pending.

Use Locust with mocked upstream for sustained 2 RPS and up to 20 active querying clients plus uploads, deletes and grant changes. Report host, data volume, run length, mutation rates, queue lag, p50/p95 by stage, first answer and total, ingestion by size/pages/modality, errors and observed parallelism. Measure local search plus fetch p95 against 2 s, healthy purge against 5 min and real first answer p95 against 8 s only with sufficient live samples. Distinguish short smoke observations from load percentiles. Estimate separate query and ingestion spend from embedding tokens, rerank units, vision and generation inputs/outputs, retries and overhead. Never default to paid sustained load.
