# P0 verification

## Executed locally

- CPU-only Compose builds and Alembic migration to revision 0003 on a fresh PostgreSQL database, private service topology and free health checks. MinIO was built from its pinned community source release after registry images were unavailable.
- `pytest -q` passed 19 tests with one PostgreSQL-only test skipped on the host. The Compose integration smoke separately exercised the cross-tenant foreign key on real PostgreSQL.
- Compose integration verified upload and download, isolation for ungranted admins and foreign tenants, direct document and artifact denial, user/group grant and revocation, CSRF, disabled accounts, server-side logout and logical plus physical deletion.
- With a strict HTTPX mock of OpenRouter and real local stores, the RAG integration verified mixed PDF evidence, citation delivery, no private marker in provider payloads, no external call for empty authorized scope, midstream revocation, duplicate deliveries, expired leases, stale replay, interruption during vector writes, transactional rollback on audit failure, malformed-file quarantine, orphan reconciliation, a late object arriving after cleanup, and purge retry after an injected Qdrant failure. A bad embedding response left the version unpublished. An owner retry published the new version.
- After two test jobs were removed from the Redis queue, a full Compose restart preserved an original, grant and vector collection and replayed pending cleanup.
- The production Next.js build and the Playwright test passed. Playwright used keyboard sign-in, a mobile reader at 390px, upload, sharing, a protected page preview, a cited answer with the mocked provider, revocation and deletion.
- A mocked same-dimension embedding model rebuild switched generations and rebuilt back to the original model. The API reported the incompatible model configuration as unready.
- Deterministic structural evaluation passed 30 expected numeric cells and 15 source structures across synthetic English and Thai PDF/DOCX samples.

## Mock-provider load result

Locust 2.40.4, 20 users ramped at five per second, local Docker Desktop on macOS. The test used a small synthetic corpus, deterministic HTTPX provider responses, simulated provider delay, real stores and mixed chat, upload and delete routes. The test worker polled the durable outbox directly, so this measurement does not benchmark Celery throughput. The configured duration was 45 seconds. Locust recorded 73 chats at 2.03 chat requests per second, 12 uploads, one delete and 20 logins. All finished requests passed its checks, including the private-marker check.

| Metric | Mock result |
|---|---:|
| Complete chat response p95 | 1.0 s |
| Dense search and authoritative fetch p95 | 117.77 ms |
| First buffered answer segment p95 | 989.22 ms |
| PDF processing p95 (14 samples including setup) | 1.36 s |
| Cleanup execution (one sample) | 59.03 ms |

No provider quota, paid usage or real inference latency was measured. The cleanup sample is worker execution time and excludes queue delay. The run measured 20 concurrent users and did not record an exact peak count of simultaneous requests.

## Pending

The initial implementation had no OpenRouter key. The follow-up live smoke passed all four configured operations and confirmed 1,536-dimensional embeddings. OpenRouter returned the upstream identifier `text-embedding-3-small` for the configured `openai/text-embedding-3-small` model. The adapter now accepts that exact alias exclusively for that model. The four successful calls reported approximately $0.0066 in provider usage. See [the live evaluation report](../../../../evaluations/results/live-summary.md) for semantic quality, the corrected scan fixture and the remaining verification. P1 remains outside this implementation.

## Offline table and figure follow-up

- All six held-out table questions abstained in the captured live run. Three labeled tables were absent from the dense top 20. The correct document had a dense text hit in all six cases. The local replay used those saved ranks to verify table lookup and context construction for all six cases. The real-store Compose regression recovered an answer from a deliberately omitted dense table, excluded a private document and withheld reranking after revocation.
- The three held-out figure responses that returned errors had the labeled figure first after reranking. The capture stores final client events and ranking, so it cannot show the raw failed provider text or identify its exact format. Local tests verified accepted citation variants, wrapping, unknown identifiers and uncited content. The real-store Compose regression streamed a figure claim with its citation split across lines and provider events.
- `pytest -q` passed 38 tests with one host-only PostgreSQL test skipped. The mocked Compose regression passed with the key unset and a private-only API network. Strict OpenSpec validation passed. This follow-up made zero paid calls. Future live runs must measure table answer quality and figure response errors after these changes. At archive, task 6.1 covers the recorded baseline only. Track post-fix verification and corrected Thai OCR in [pending live evaluation](../../../../evaluations/pending-live.md).

## Acceptance status by ID

| ID | Observed evidence | Remaining verification |
|---|---|---|
| AC01 | Mocked mixed PDF reached READY and produced a protected citation. Native text, table and image provenance passed parser tests. | Confirm natural-language answers for each modality with live inference. |
| AC02 | Thai/English scan and PNG/JPEG routing fixtures passed. The vision mock validated inline image payloads and uncertainty. | Measure live Thai and English transcription accuracy. |
| AC03 | Private and cross-tenant direct routes returned 404. Captured mock rerank and generation requests excluded a private marker. | |
| AC04 | Committed user and group sharing and revocation changed read access. | Exercise overlapping grants and membership changes in a combined regression. |
| AC05 | Simulated Qdrant cleanup failure left content inaccessible. The retry converged and exact vector count became zero. | Measure healthy purge lag under larger batches. |
| AC06 | Deleting during vector upsert blocked publication and stale job replay. | Extend barriers to the full vision and embedding stage matrix. |
| AC07 | Duplicate delivery, expired lease and Redis queue loss recovered without exposing stale evidence. | Repeat forced worker crash after manifest and upsert across larger batches. |
| AC08 | No tool payload was sent. Untrusted rank text and malformed vision output were rejected. | Validate prompt injection cases across bilingual live fixtures. |
| AC09 | Empty authorized scope abstained with zero calls; thresholds and abstention are implemented. | Measure false abstention and relevance on held-out labels. |
| AC10 | Same-tenant constraints and ungranted admin, cross-tenant document and artifact denial passed. | |
| AC11 | Bounded 429 retry, malformed OCR, missing credentials and partial-stream failures passed contract tests. | Validate live quota behavior and degraded relevance. |
| AC12 | Mock load achieved 2.03 chat requests/s with 20 users and mixed mutations. | Live timing and quota checks. |
| AC13 | Midstream revocation suppressed the following answer segment. | Exercise all connection-loss and session-disable race variants. |
| AC14 | Two broker messages removed before Compose restart. Persistent files, grants, collection and cleanup recovery passed. | |
| AC15 | CPU-only build, dependency review and strict mock URL assertions completed. | |
| AC16 | Wrong model and invalid results rejected. Same-width generation rebuild and switch back passed with mocks and real Qdrant. | Live smoke confirmed 1,536 dimensions and the upstream model alias. |
| AC17 | Invalid rerank mappings rejected. Stream validates server-issued citation IDs and used protected source links in the browser. | Extend adversarial output cases. |
| AC18 | No-key readiness and smoke checks failed before inference. | |
| AC19 | DOCX headings, tables and image ordering and PDF native table extraction passed structural tests. | |

## Archive regression on 2026-12-29

- Host pytest passed 38 cases. The skipped tenant constraint case passed separately on migrated disposable PostgreSQL, for 39 total. Structural extraction passed 30 numeric cells and 15 source structures. Both ranking reports covered all 22 saved held-out cases.
- Compose acceptance, mocked RAG, and restart after Redis loss passed with temporary stores and no provider key. Type checking, production build and all five Playwright cases passed, including sharing and revocation and four viewport sizes.
- The 45-second Locust mock run ramped to 20 users at five per second. All 117 requests passed, including 89 chats at 2.11 per second with p95 of 1.4 seconds, six uploads, two deletes and 20 logins. The mock worker bypasses Celery. These numbers do not estimate live provider latency.
- No paid calls were made during archival. The remaining verification column above records follow-up coverage. The [live checklist](../../../../evaluations/pending-live.md) tracks post-fix quality separately from P1.
