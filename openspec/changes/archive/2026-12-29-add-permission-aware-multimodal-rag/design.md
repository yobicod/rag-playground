## Context

PRD.md v2.0 §§1–13 is authoritative. The workspace contains the PRD and an empty spec-driven baseline. All choices below are proposed for approval. See [proposal](proposal.md) and [test strategy](testing.md).

## Goals / Non-Goals

Make authorization and version checks independently testable at every disclosure boundary. Keep one shared Python domain layer and one authoritative lifecycle. Operate on synthetic insurance data only. Exclude local inference (including OCR, layout, sparse encoders and judges), direct provider clients, LangChain, LangGraph, agents, history, extra search services, P2 features and compliance claims.

## Decisions

### 1. One policy for all paths (FR-01, FR-02, FR-05, FR-06)

Next.js/TypeScript uses same-origin FastAPI routes from PRD §7. Share SQLAlchemy repositories, Pydantic contracts and native Python services between the API and Celery. Compose isolates PostgreSQL, Qdrant, MinIO and Redis. Run dispatch and reconciliation as a polling command from the same backend image. Use async API I/O, pooled clients and a bounded separate worker pool. No service bus or separate policy engine.

Use Argon2id and short-lived signed JWTs in HttpOnly SameSite cookies, Secure on HTTPS with documented localhost exception. Check signature with pinned algorithm, issuer, audience, expiry, current account and session ID against a small PostgreSQL session table for immediate logout. Enforce CSRF and origin checks on mutations. Seed accounts and manage groups via admin CLI. Use Redis rate limits for login and per-user chat, with bounded admission on dependency failure.

Alembic follows §6. Use tenant-qualified foreign keys across owners, memberships and separate unique user/group read grants to avoid unchecked polymorphic IDs. Index tenant/status, owner, membership and both grant directions. Use a shared SQL predicate for active identity, same tenant, non-deleted document and ownership or current grant. Further restrict management to owner and retrieval to READY. Admin manages accounts only. Never cache grants in JWT, Redis or vectors. Re-read in fresh short transactions, avoiding stale ORM state.

Apply to paginated counts, metadata, downloads, permissions, retries, deletes, citation targets and nested artifacts bound to their parent and version. Return 404 for inaccessible IDs. Restrict principal lookup to tenant. Stream from private MinIO through authorized API with private no-store responses and sanitized attachment names. Serve safe rendered previews, never raw executable markup. UI polls status, exposes owner actions and reopens sources through the API.

### 2. Durable intent and publication (FR-02, FR-03)

Disclose remote processing before upload and require acknowledgement. Stream with §11 limits (initial 25 MB, 100 PDF pages), check signatures, MIME and parseability. Bound decompressed bytes, pixels, CPU, memory and time in an isolated parsing subprocess without credentials or network. Ignore external DOCX relationships. Reject invalid input and isolate suspicious objects from download and processing pending disposal.

Write original under opaque tenant/document prefix, then commit PENDING v1, owner, consent and unique outbox event together. Return 202 after commit. On rollback compensate only confirmed orphan objects. For ambiguous commits or crashes sweep unreferenced prefixes after a grace period exceeding upload timeout, rechecking PostgreSQL first.

Dispatch due events with short claims and only event ID, document ID and version in Redis. Keep PostgreSQL work unresolved until completion. Worker verifies event binding, tenant, eligibility and version and claims an expiring lease with a fresh token. Renew during bounded work. Require token and version on mutations. Reconcile expired claims, lost deliveries and unfinished cleanup at startup and periodically. Cap dispatch backlog and retries with jitter. Surface exhausted failures for redrive.

PENDING → PROCESSING → READY or FAILED. Owner retry replaces FAILED with PENDING at the next version, keeping original and removing old derivatives. Persist a complete ordered extraction manifest as versioned canonical chunk rows before embedding. Reuse it after crashes to prevent nondeterministic OCR changing ordinal meanings. Use unique (document, version, ordinal) and deterministic UUIDs for chunks and points. Recheck processing consent, status, lease and version before each external attempt and write. After acknowledged upserts for the full manifest, atomically condition READY and event completion on the same version, claim and active index. Never serve partial results.

### 3. Deletion wins (FR-05)

Owner deletion uses a short row transaction from any live state. Increment version, set terminal DELETED, enqueue cleanup, set cleanup PENDING, remove grants, record content-free audit and return 202. Logical deletion never waits for external storage. Bind object paths to immutable IDs so filename and other content-bearing metadata can be scrubbed.

Serialize per-document ingestion storage writes and cleanup using the same session advisory lock on a dedicated connection with bounded acquisition, I/O and explicit release. Recheck claim and state after acquisition. Keep database transactions closed across network I/O. Do not hold the lock during model calls. Discard stale responses. On connection loss stop writing and reconcile ambiguous outcomes.

Cleanup PENDING → PROCESSING → COMPLETE or FAILED with redrive. Remove every matching vector across serving, staging and retired collections, all chunk/FTS rows, originals, crops, extracts, temporary files and caches. Confirm empty filtered counts, prefix listings and SQL rows before marking complete. Retain minimal non-content tombstone and audit. Retry partial deletes idempotently. Periodically check tombstones including completed ones for late writes, reopen cleanup on residue and measure lag from deletion commit. Missing store access cannot prove absence.

### 4. Extraction and inference (FR-03, §3.2)

PyMuPDF extracts native spans, blocks, geometry and tables. Route sparse/scanned pages, meaningful figures and failed or ambiguous grids (missing headers, inconsistent columns) to bounded renders or tiles. Prefer native text for overlapping regions, retain distinct table and figure evidence. python-docx walks ordered headings, paragraphs, tables and inline pictures. Pillow normalizes image orientation and size. Record unsupported elements explicitly and fail required omissions. Preserve PDF page/bounds, DOCX section/ordinal or image reference, crop, method, model, uncertainty and structured rows. Chunk by structure near 512 estimated tokens with 64 overlap, repeat table headers and units, respect input limits. Never fill missing values.

HTTPX uses one server-only TLS base https://openrouter.ai/api/v1 with Bearer auth and relative POST paths. Disable redirects to other hosts. Defaults below follow §3.2 and require live validation.

| Path | Configurable model | Contract |
|---|---|---|
| /responses | google/gemini-3.5-flash | input_text and base64 input_image, nonstreaming. Parse output items into validated verbatim OCR, headers/rows, description and uncertainty. Retry malformed output within cap. |
| /embeddings | openai/text-embedding-3-small | float encoding, batches initially 32, same-model single inputs if arrays unsupported. Validate bijective indices, finite numbers and dimensions. |
| /rerank | cohere/rerank-v3.5 | query, ordered allowed strings, top_n. Validate unique in-range indices and finite relevance_score. Use canonical strings only. |
| /chat/completions | google/gemini-3.5-flash | Separate chat setting, system/user messages, stream enabled, bounded output, no tools or browsing. Parse choices delta content only, usage and completion separately. |

Start with §11 deadlines, at most three retries for transient errors with exponential jitter and Retry-After within deadline. Reauthorize every attempt. Stop on permanent errors, policy mismatch or partial generation. Bound aggregate query and ingestion concurrency separately (initial 20 and 2 across configured replicas). Use shared PostgreSQL budget reservations before dispatch, settle actual usage conservatively including ambiguous retries. Reject exhausted queries safely and pause queued ingestion with visible reason. Enforce required provider preferences including ZDR when configured or block the operation. Log only operational metadata.

### 5. Retrieval and delivery (FR-04, FR-05)

1. Intersect optional IDs with the authorized READY relation. Omitted means all, empty means none. Abstain before embedding if empty. Bind the question embedding and search to one active generation.
2. Request 20 cosine hits with indexed tenant, generation and exact allowed (document, version) pairs, grouping document IDs by version. Independent ID and version lists would admit invalid combinations. Store §6 identifiers/type/page only alongside vectors. Join untrusted hits back to canonical rows using full matching identity and current ACL in the content-selecting query.
3. Immediately before reranking, recheck every candidate. Use about five results, limited by context budget. Abort on malformed mappings. Only transient ranking outage permits explicitly degraded filtered order with its own calibrated relevance rule. Abstain if unsupported, uncertain or insufficient. Recheck selected sources before generation and abstain on lost access. Authority unavailable means safe error.
4. Delimit untrusted excerpts with server-issued evidence IDs. Request cited claims or abstention. Parse upstream SSE into bounded claim segments, buffering split markers. Reject unknown IDs, unsupported reference syntax and uncited factual segments. Render escaped text and server-built links only. IDs establish membership, semantic support still requires evaluation.
5. POST fetch SSE emits sources, delta, done (usage/degraded state) or safe terminal error. Immediately before each delivery including sources and citations, recheck **all** generation evidence and session in one fresh query. On denial or database failure discard buffers and cancel upstream best-effort. Abort on disconnect. No shared answers, persisted chat or automatic continuation.

For English and Thai questions that ask for table values, reuse the question vector to query at most six table hits from the first three distinct authorized documents in dense rank order. Filter by tenant, active index, chunk type and exact document versions. Recheck the canonical chunk type and authorization in PostgreSQL. Deduplicate within the existing 20-candidate limit and use only the original dense order on a reranker outage. Include chunk kind and authorized section or page in the text supplied for reranking and generation. The change works with existing vectors.

Normalize validated double-bracket, single-bracket and lenticular-bracket citations to the existing client format. Buffer wrapped claims and reject unknown references, malformed markup and uncited paragraphs before emission. Record a content-free invalid-citation event to help distinguish formatting failures from other provider errors in future runs.


## Risks / Trade-offs

| Risk | Mitigation and residual limitation |
|---|---|
| Critical – revoke between check and send | Fresh checks and small segments bound exposure. Previously sent bytes, including provider requests, cannot be recalled. More checks raise database load. |
| Critical – delayed write after lock loss | Locks coordinate healthy writers only. Version checks block visibility, tombstone sweeps repair late data. Five minutes is a healthy-service target for local active stores only. Backups and provider retention remain separate. |
| High – stale or broad filters crowd out evidence | Exact version groups, indexed filters and authoritative joins. Measure filter size and recall as grants grow before adding batching. Never fall back to unrestricted search. |
| High – plausible OCR errors and false citations | Preserve uncertainty and location, evaluate Thai numbers, units and diagrams separately, review claim support and abstain on ambiguity. |
| High – provider drift, cost or unavailable policy | Recheck catalogs, pricing, quotas and routing per endpoint before live use. Smoke-test with consent. Block incompatible settings without substitution. |
| Capacity – worker saturation delays purge | Prioritize cleanup between bounded jobs, monitor oldest pending event and throttle ingestion. Measure mixed load before adding workers. |

## Migration Plan

Bootstrap persistent Compose volumes, apply migrations and seed two tenants. Run a separate budgeted smoke command to confirm model contracts and dimension (1536 provisional) before creating the live collection. Readiness compares configuration, registry and collection without paid calls. For model changes pause publication, build a separate generation from current eligible chunks with deletion checks, verify full coverage and atomically switch registry and chunk index references in PostgreSQL. Drain old queries or reject changed generations. Keep deletion active across both. Roll back only to a complete compatible generation after rechecking coverage, otherwise fail closed and rebuild. Preserve tombstones and outbox across application rollback.

## Open Questions

Measure corpus size, mutations, host resources, quota, approved spending, Thai accuracy and practical thresholds. Record actual values with test results. Review PyMuPDF distribution terms before use beyond the assignment.
