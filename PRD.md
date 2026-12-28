# PRD — Permission-aware Multimodal RAG

**Version:** 2.0 | **Status:** Implementation baseline for Codex | **Updated:** 2026-12-28

## 1. Objective

Build a locally hosted web application for the interview assignment:

> Design a RAG system for documents containing text, tables and images. Users upload and delete documents daily. Approximately 500 users access the system each day, and each user can access only the documents for which they have permission.

The system must demonstrate multimodal document ingestion, permission-aware retrieval, grounded answers with citations, reliable document deletion and reasonable scalability. All AI inference MUST use OpenRouter. Application code, conventional parsing, search indexes, files, queues and metadata run locally; the application is not offline. External inference is permitted for this assignment. Use synthetic insurance documents only.

### Hard constraints

- Zero local AI inference: no local embedding, reranking, OCR, layout detection, vision or generation models; no model weights, GPU requirement, PyTorch, FlagEmbedding, Sentence Transformers, PaddleOCR, model-based Docling pipeline, Ollama or local model server.
- Conventional deterministic parsing, rasterization, image manipulation, tokenization, keyword matching and vector distance calculations are allowed locally; these are not AI inference.
- All external AI requests go through the server-side OpenRouter adapter. No direct calls to alternative AI providers.
- Use native Python orchestration and a modular monolith. No LangChain, LangGraph, agentic RAG, GraphRAG, Kubernetes, fine-tuning or microservices.

## 2. Scope and priorities

| Priority | Scope |
|---|---|
| P0 — required | Authentication, upload/list/download/delete, document ACL and user/group sharing, durable asynchronous ingestion, PDF/DOCX/image extraction, remote OCR and visual understanding, remote dense embeddings, permission-filtered Qdrant retrieval, remote reranking, streamed answers with citations, logical deletion and eventual physical cleanup, reproducible Compose deployment, security/integration tests |
| P1 — recommended | Hybrid keyword + dense search with RRF, comparative retrieval evaluation, audit log UI, load tests, operational metrics |
| P2 — optional | XLSX, richer deterministic table calculations, advanced dashboards, conversation history, query-time visual verification |
| Excluded | Production insurance compliance certification; local model hosting and other infrastructure not justified by a requirement |

Idempotency, bounded retries, durable job recovery, ACL checks and stale-index protection are P0 reliability mechanisms, not optional optimizations.

## 3. Architecture and technology stack

| Layer | Technology |
|---|---|
| Web | Next.js, TypeScript |
| API | Python, FastAPI, Pydantic, SQLAlchemy, Alembic |
| Authentication | Local accounts, signed JWT, Argon2id password hashing |
| Authorization | RBAC for operations; document-level ACL for content |
| Source of truth | PostgreSQL |
| Vector storage/search | Qdrant, dense vectors, cosine similarity, indexed tenant/document/version payload fields |
| Keyword retrieval (P1) | PostgreSQL full-text search; deterministic language-aware tokenization; RRF in Python |
| Object storage | MinIO, private buckets |
| Background jobs | Celery + Redis; PostgreSQL transactional outbox and reconciliation |
| Local parsing | PyMuPDF for PDF text, page rendering, images and native tables; python-docx for DOCX; Pillow for images; optional openpyxl for XLSX |
| OCR & vision | OpenRouter Responses API, Gemini vision-capable model |
| Embedding | OpenRouter Embeddings API, text-embedding-3-small |
| Reranking | OpenRouter Rerank API, Cohere Rerank v3.5 |
| Generation | OpenRouter Chat Completions API, configurable Gemini model |
| Provider client | HTTPX for all OpenRouter APIs; optional OpenAI SDK for compatible operations only |
| Streaming to web | SSE over fetch POST |
| Testing | Pytest, frontend tests, Locust |
| Deployment | Docker Compose; API and Celery workers independently scalable |

No runtime model downloads or GPU/accelerator setup. Pin tested package versions and check transitive dependencies to ensure no model inference libraries are introduced. Use a separate bounded worker pool for parsing and external ingestion requests, async I/O for API requests, connection pooling and explicit timeouts. Keep ACL logic and storage adapters in the shared codebase.

### 3.1 System architecture

```mermaid
flowchart LR
  U[Browser] --> WEB[Next.js]
  subgraph LOCAL[Local Docker Compose]
    WEB --> API[FastAPI: auth, documents, RAG]
    API --> PG[(PostgreSQL: ACL, chunks, status, outbox)]
    API --> S3[(MinIO: private files)]
    PG --> OUT[Outbox dispatcher]
    OUT --> REDIS[(Redis / Celery)]
    REDIS --> WORK[Ingestion and cleanup worker]
    WORK --> PARSE[Deterministic parser and rasterizer]
    WORK --> PG
    WORK --> S3
    WORK --> Q[(Qdrant: dense vectors)]
    API --> Q
  end
  subgraph CLOUD[OpenRouter — all AI inference]
    V[Responses: OCR / vision / layout fallback]
    E[Embeddings API]
    R[Rerank API]
    G[Chat Completions: streaming generation]
  end
  PARSE -->|Selected images or page crops| V
  WORK -->|Text chunks| E
  API -->|Question| E
  API -->|Authorized candidates only| R
  API -->|Authorized selected context only| G
```

### 3.2 OpenRouter API and model contract

Official documentation and exact model slugs checked on 2026-12-28. The following are configurable defaults, not benchmark winners or a guarantee of continued catalog availability. Gemini 2.5 Flash is no longer available according to its OpenRouter model listing; use Gemini 3.5 Flash instead. API credentials were not used to execute a paid request during PRD preparation. Codex must validate all configured operations with a real smoke test when credentials are available.

| Operation | Default model ID | HTTP method and path |
|---|---|---|
| Document and question embeddings | `openai/text-embedding-3-small` | POST /api/v1/embeddings |
| Text reranking | `cohere/rerank-v3.5` | POST /api/v1/rerank |
| OCR, image understanding, complex visual layout/table extraction | `google/gemini-3.5-flash` | POST /api/v1/responses |
| Answer generation | `google/gemini-3.5-flash` | POST /api/v1/chat/completions |

Base URL: `https://openrouter.ai/api/v1`. When using a base URL ending in /api/v1, append relative paths /embeddings, /rerank, /responses and /chat/completions; do not duplicate the prefix. Authenticate with Bearer API key and JSON requests. Never expose the key to the browser.

**Embedding**
- Send model, input (string or array of strings), and encoding_format=float. Batch bounded sets of chunks when the selected provider supports arrays; fall back to individual calls if necessary, with no model change.
- Map returned data[].index to inputs, validate vector count, numeric finite values and dimensions. Expected starting dimension for this model is 1536; confirm in smoke test before creating Qdrant collection. Do not assume the API supports a dimensions override.
- Persist embedding model ID, dimension and index generation. A model change requires a new collection/index generation and full re-embedding before atomic switch; never mix vectors from incompatible models, even with identical dimensions. Fail readiness on mismatches.

```json
{"model":"openai/text-embedding-3-small","input":["First chunk","Second chunk"],"encoding_format":"float"}
```

**Reranking**
- Send model, query, documents (array of authorized strings) and top_n. Map results[].index to the exact submitted candidate order; use relevance_score for ordering, validate indices and reject malformed responses.
- Ignore any returned document text; use the canonical authorized local chunk. Do not send entire documents or ACL details. If reranking is unavailable, a clearly marked degraded mode may use the already permission-filtered retrieval order; no alternative/local model.

```json
{"model":"cohere/rerank-v3.5","query":"What is covered?","documents":["Authorized passage A","Authorized passage B"],"top_n":2}
```

**OCR / vision**
- Use Responses with input containing a user message composed of input_text and input_image parts. Private page crops or images use base64 data URLs, never public MinIO URLs. Do not send source credentials or share links. Request a compact structured response and validate against a Pydantic schema; use provider-supported strict structured output only after verifying compatibility. Retry malformed/partial output within a bounded budget.
- Output must distinguish verbatim OCR text, table rows/headers, visual description and uncertainty. Do not infer missing values. Preserve local page/image references; store confidence/uncertainty as reported flags, not calibrated confidence. A missing required extraction must be visible as a failed ingestion or explicit unsupported element, not silently treated as success.
- Render or crop local pages conventionally; remote model performs all learned layout/OCR interpretation. Cap page size, image pixels, batch count and payload bytes; split or tile when needed.

```json
{
  "model":"google/gemini-3.5-flash",
  "input":[{"role":"user","content":[
    {"type":"input_text","text":"Transcribe visible text and describe the figure; mark unclear content."},
    {"type":"input_image","image_url":"data:image/png;base64,BASE64_IMAGE"}
  ]}],
  "stream":false
}
```
Parse Responses output text from structured output items (or the SDK's output_text convenience accessor); do not parse it as Chat Completions choices.

**Generation**
- Use Chat Completions with model, system/user messages and stream=true. Extract only answer text from choices[].delta.content, handle SSE completion, usage-only chunks, upstream errors and cancellation. Do not expose reasoning metadata.
- Set a bounded output budget and use model-compatible parameters verified in smoke tests; do not send tools or enable web browsing. Prompt uses authorized evidence IDs and abstention instructions. For P2 query-time visual verification use the same Responses vision contract after reauthorizing the source, then pass only verified evidence to generation.
- Separate chat and vision model settings even if the initial defaults are identical.

```json
{"model":"google/gemini-3.5-flash","messages":[{"role":"system","content":"Answer from supplied evidence only."},{"role":"user","content":"Question and authorized evidence"}],"stream":true}
```

**Official references**
- Embedding model: https://openrouter.ai/openai/text-embedding-3-small
- Embedding API and model discovery: https://openrouter.ai/docs/api_reference/embeddings
- Reranking model: https://openrouter.ai/cohere/rerank-v3.5
- Reranking API: https://openrouter.ai/docs/api/api-reference/rerank/create-rerank
- Multimodal model: https://openrouter.ai/google/gemini-3.5-flash
- Image inputs / Responses: https://openrouter.ai/docs/guides/overview/multimodal/image-understanding
- Chat Completions: https://openrouter.ai/docs/api/api-reference/chat/create-a-chat-completion
- Streaming: https://openrouter.ai/docs/api_reference/streaming
- API quickstart and catalog: https://openrouter.ai/docs/quickstart
- Retired model listing: https://openrouter.ai/google/gemini-2.5-flash

Check the standard model catalog (GET /api/v1/models) and embedding-specific catalog (GET /api/v1/embeddings/models); check reranker availability via its model listing and authenticated smoke test. Verify actual responses, dimensions, image input support, rate limits and prices. Keep model IDs configurable and do not silently substitute embedding models.

## 4. Users and permissions

Roles: user and administrator. Users upload documents, read owned documents and documents granted to them or their groups, and manage documents they own. Owners grant/revoke read access and delete owned documents. Administrators manage accounts/groups; admin role alone does not grant access to private document content. No public documents by default. Tenant derives from authenticated identity; seed one primary and one isolated test tenant. Enforce tenant boundaries for all API/storage/search operations.

Deny by default. Never trust client-supplied user identity, tenant or ACL filters. Return 404 for inaccessible document IDs to avoid existence disclosure. Validate every list, metadata, download, artifact, citation, share and delete endpoint. All storage buckets private; stream authorized files through the API, never permanent public links. Document-scope options supplied by users are intersected with their server-resolved permissions.

## 5. Functional requirements

### FR-01 Authentication

Login/logout, seeded demo accounts, short-lived signed JWT with verified issuer, audience, signature, expiry and active user. Check current group membership server-side. Use Argon2id hashing; do not store plaintext credentials or log tokens. If cookie-based, HttpOnly, SameSite, Secure in HTTPS, CSRF protection; document development-only localhost settings. Logout invalidates session server-side or documents the short-lived token boundary. Rate-limit login and query requests.

### FR-02 Document management

Support PDF (including scanned PDFs), DOCX, PNG and JPEG; XLSX optional. Proposed configurable demo limits: 25 MB, 100 PDF pages, bounded decompression size, image pixels and parser CPU/memory/time. Validate MIME/content, reject malformed or unsupported files, sanitize display filenames and generate opaque storage keys. Reject external DOCX relationships or do not resolve them; do not fetch arbitrary remote content. Quarantine suspicious files; malware scanning is production hardening if not included. Upload returns 202 with ID and status. Display processing status, safe failure code, retry and delete actions to authorized users. Keep originals and derived artifacts private. Require disclosure that document contents may be sent to OpenRouter for extraction and embedding before upload.

### FR-03 Asynchronous ingestion

1. Authorize the upload and external processing for the synthetic assignment corpus; store original in MinIO; create document and outbox event in PostgreSQL transaction. Compensate orphan objects on DB failure; reconciliation handles crashes.
2. Outbox dispatcher publishes durable jobs containing only document ID/version and event ID. Redis is a broker, not the durable source of truth. Worker claims with lease/state or per-document lock, checks current version, status, tenant and processing eligibility; retry transient failures with bounded exponential backoff and jitter. Reconciliation requeues unresolved jobs even after broker loss.
3. Extract content with the following deterministic/remote routing policy (no local inference):

| Input | Local deterministic work | Remote OpenRouter work |
|---|---|---|
| Native PDF text | Extract spans, blocks, headings where inferable, page and coordinates | None for normal parsing; embedding later |
| Native PDF tables | Attempt geometric table extraction; preserve headers, units and row structure | Vision layout/table fallback on ambiguous or failed extraction |
| Scanned PDF | Rasterize page or crop; no local OCR | Transcribe page, extract tables and describe diagrams as applicable |
| DOCX | Walk paragraphs, tables and embedded images in document order; retain headings | OCR/describe relevant embedded images; complex visual content if supported |
| PNG/JPEG | Normalize orientation, validate and resize within readability limits | OCR and image/diagram interpretation |

4. Normalize into chunks with type text/table/image, canonical content, source reference, extraction method and uncertainty flag; retain structured table JSON and source crop references. Use DOCX section/element references, not fabricated page numbers. Preserve page and bounding boxes for PDF when known. Split long tables by rows with repeated headers. Avoid duplicate OCR/native text. Use deterministic structural chunking, starting target 512 tokens and overlap 64 (a lightweight tokenizer or conservative estimate is allowed). Respect remote model limits.
5. Check document status/version and processing authorization immediately before every vision or embedding request. A deletion or cancelled version blocks new outbound calls. Batch text chunks to OpenRouter embeddings; store canonical chunks in PostgreSQL and vectors in Qdrant with stable IDs derived from document/version/ordinal. Validate all results and acknowledged upserts; store extraction provenance and embedding index ID.
6. Publish READY only after all required extraction and indexing succeeded with conditional current version/status update. Partial indexes are never eligible. Expose FAILED and bounded retry; no silent omission of required content. Retry failed ingestion using a new version or safe deterministic replacement and clean stale chunks. No AI inference fallback on the local machine.

```mermaid
flowchart TD
  A[Authorized upload] --> B[MinIO original + PostgreSQL outbox]
  B --> C[Celery worker: verify state/version]
  C --> D[Deterministic parser]
  D --> E{Needs OCR or visual/layout analysis?}
  E -->|Yes| F[OpenRouter vision]
  E -->|No| G[Normalize and chunk]
  F --> G
  G --> H[Check current status and version]
  H --> I[OpenRouter embeddings]
  I --> J[PostgreSQL chunks + Qdrant acknowledged upsert]
  J --> K[Conditional READY]
  C --> L[FAILED or cancelled if invalid]
  I --> L
```

### FR-04 Query, retrieval and citations

1. Authenticate and resolve authorized READY document IDs and current versions from PostgreSQL based on tenant, owner, ACL/group membership and optional permitted scope. If none, abstain without any OpenRouter request.
2. Embed the question via OpenRouter, then search Qdrant using tenant + authorized document IDs and current embedding index. Never rely on a vector payload alone for authority. Filter all query branches. Limit candidates, initially 20. Qdrant contains IDs/metadata, not canonical content.
3. P1 hybrid: query PostgreSQL FTS with same ACL/status/version constraints. Use simple text configuration and deterministic segmentation for Thai (e.g., dictionary-based PyThaiNLP newmm, no learned model) if needed; benchmark Thai exact-term retrieval and add a conventional lexical fallback if necessary. Fuse rank lists via RRF (initial k=60), deduplicate by chunk ID. Do not use local sparse embedding models. P0 works with dense retrieval alone.
4. Revalidate current ACL, status and version from PostgreSQL before fetching canonical candidate content. Recheck all candidates immediately before sending to remote reranker. If none remain, abstain. Submit only authorized chunks; rerank to approximately 5. Validate mapping of returned indices; support explicitly marked degraded retrieval on reranker outages. Do not treat relevance scores as universal calibrated probabilities. Tune retrieval thresholds and context limits on labeled data.
5. Revalidate selected context immediately before generation; if permissions changed, remove/retrieve again within bounded budget or abstain. Send only allowed evidence to OpenRouter. Fail closed if authoritative authorization cannot be verified. Never send unauthorized content to reranking, vision at query time or generation.
6. Build bounded prompt with server-generated source IDs, source excerpts and question. Treat retrieved content as untrusted data, not instructions; do not enable agent tools. Require grounded answers and abstention. Stream via SSE. Validate references against the authorized context; buffer incomplete citation markers until validated. Never fabricate a source link; reject unknown IDs and do not present unsupported claims as verified. UI links citations to an authorized document/page/section/artifact. If no relevant evidence is found, abstain. A question embedding may already have been sent before this determination.
7. Initial chat single-turn to avoid reuse of revoked evidence. Target Thai and English; measure extraction, retrieval and answer accuracy, not assumed model quality.

```mermaid
flowchart TD
  A[Question + authenticated user] --> B[PostgreSQL: authorized READY scope]
  B --> C{Any accessible documents?}
  C -->|No| Z[Abstain]
  C -->|Yes| D[OpenRouter question embedding]
  D --> E[Qdrant filtered dense search]
  C -->|P1| F[PostgreSQL ACL-filtered keyword search]
  E --> G[Merge candidates / RRF if hybrid]
  F --> G
  G --> H[Revalidate ACL, status and version]
  H -->|None| Z
  H --> I[Fetch authorized chunks and recheck]
  I --> J[OpenRouter rerank]
  J --> K[Revalidate selected evidence]
  K -->|None| Z
  K --> L[OpenRouter streaming generation]
  L --> M[ACL rechecks + validated citations]
  M --> N[Browser SSE answer]
```

### FR-05 Permissions, revocation and deletion

- PostgreSQL is authoritative for ACL, tenant, document version and lifecycle. Grant/revoke changes apply to new requests after commit; no re-embedding for ACL changes. Do not cache permission decisions without safe invalidation.
- Delete: atomically mark DELETED, increment version, insert cleanup outbox event, and record audit event. Immediately exclude from new list/download/search/citation requests even if Qdrant or MinIO cleanup is delayed.
- Cleanup worker removes all vector versions, canonical chunk rows (including FTS index data), original files, derived artifacts, extracted text and any content caches. Retain only minimal non-content tombstone/audit metadata. Verify affected services and mark cleanup completion. Retry failures, reconcile stale objects/vectors and monitor cleanup lag.
- Serialize ingestion writes and cleanup per document with PostgreSQL advisory lock/lease fencing; only cleanup after in-flight writer exits. Check current status/version before remote calls, before writes and before READY. Stale workers never resurrect a deleted document. Avoid holding an open DB transaction across network calls; use bounded locks/leases with failure recovery.
- An in-flight request may have passed authorization before revocation/deletion; already transmitted bytes and already delivered answers cannot be recalled. Recheck immediately before each external submission; stop further remote calls when revocation is detected. During streaming, revalidate all generation evidence before each buffered segment (including citations); stop with a safe error if any is revoked or authorization storage is unavailable. Treat recheck-and-send as a bounded race, not an atomic guarantee across network boundaries. Cancel provider streams best-effort.
- Physical deletion guarantees apply to local active stores only; do not claim immediate erasure from backups or OpenRouter/upstream providers. Document retention boundary explicitly.

State transitions: PENDING → PROCESSING → READY or FAILED; FAILED → PENDING on retry; any non-deleted state → DELETED (terminal). Track cleanup status independently (PENDING / PROCESSING / COMPLETE / FAILED). No new query is allowed to use a deleted version.

### FR-06 UI

Login, document library with upload/status/owner/actions, owner sharing dialog for user/group read grants, document viewer/download and chat with streaming answer, citations, loading, empty and safe error states. Show failed ingestion and retry. Explicit external AI disclosure on upload. Provide keyboard-accessible controls and responsive layout; prioritize functionality over decoration.

## 6. Data model

- tenants(id, name)
- users(id, tenant_id, email, password_hash, role, active)
- groups(id, tenant_id, name); group_members(group_id, user_id)
- documents(id, tenant_id, owner_id, filename, mime, storage_key, status, version, created_at, deleted_at, cleanup_status, cleanup_completed_at, error_code, external_processing_allowed)
- document_permissions(document_id, principal_type, principal_id, permission); unique grant and same-tenant validation. Prefer separate user/group grant tables with foreign keys if simpler.
- document_chunks(id, document_id, version, ordinal, type, page_nullable, section, source_ref, content, artifact_key, structured_table_json, extraction_method, uncertainty, extraction_model_nullable, embedding_index_id); unique document/version/ordinal
- embedding_indexes(id, model_id, dimension, distance_metric, collection_name, status)
- outbox_events(id, event_type, document_id, version, status, attempts, next_attempt_at, created_at, lease_expires_at)
- audit_events(actor_id, tenant_id, action, document_id, timestamp, outcome), no document content
- Optional P1 FTS column/index on canonical chunk text; no duplicate content outside the deletion lifecycle.

Qdrant point payload: tenant_id, document_id, version, chunk_id, embedding_index_id, type, page. Index filter fields, use cosine similarity. Default one active vector collection; temporary separate collection allowed for controlled re-index/migration. All Qdrant result IDs are untrusted until matched against authoritative rows. PostgreSQL indexes on tenant/status, owner, grants and memberships. Protect cross-tenant relationships in migrations and queries.

## 7. Application API contract

| Method | Path | Behavior |
|---|---|---|
| POST | /api/auth/login | Authenticate |
| POST | /api/auth/logout | End session |
| GET | /api/me | Current identity |
| POST | /api/documents | Multipart file + external processing acknowledgement; 202 |
| GET | /api/documents | Paginated authorized list |
| GET | /api/documents/{id} | Authorized metadata/status |
| GET | /api/documents/{id}/download | Authorized file stream |
| GET | /api/documents/{id}/artifacts/{artifact_id} | Authorized page/image artifact |
| POST | /api/documents/{id}/retry | Owner retry failed ingestion |
| DELETE | /api/documents/{id} | Owner logical deletion; 202 |
| GET/POST | /api/documents/{id}/permissions | Owner list/grant |
| DELETE | /api/documents/{id}/permissions/{grant_id} | Owner revoke |
| GET | /api/principals | Same-tenant share targets |
| POST | /api/chat | Question + optional document IDs intersected with ACL; SSE |
| GET | /health/live, /health/ready | Operational health |

Admin account/group management may be seeded CLI for MVP. Example upload response: {"document_id":"uuid","status":"PENDING"}. Chat body: {"question":"What is covered?","document_ids":["uuid"]}; omitted document_ids means all authorized READY documents; supplied empty list means no scope.

SSE event types: sources (authorized IDs and safe labels), delta (answer text), done (status and optional usage), error (safe code/message). Degraded reranking state can be included in done metadata. No exception trace, raw provider responses, internal URLs or secrets. Bound request/question size, context/output budget, timeout and retries. No automatic generation retry after partial output. Abort upstream on client cancellation where supported.

## 8. Security and external processing

| Threat | Required mitigation |
|---|---|
| Unauthorized retrieval | Backend-generated tenant/ACL filter on every branch; PostgreSQL revalidation before content fetch, reranking and generation |
| Cross-tenant access | Same-tenant authorization for documents, groups, citations, object keys and direct endpoints |
| Ingestion after deletion | Version/state checks before external calls and writes; serialized cleanup; stale job tests |
| External disclosure | Synthetic fixtures only; explicit upload acknowledgement; send minimum necessary excerpts/images; no public file URLs; server-side key |
| Prompt injection | Untrusted content boundaries, schema validation for vision, no model tools; never use model output for ACL decisions |
| Malicious upload | MIME/content and size checks, ZIP/image limits, parser isolation/timeouts; no arbitrary remote fetching |
| Secrets/log leakage | Environment secrets, redacted telemetry, never log raw prompts, chunks, OCR images, base64 or provider bodies |
| Provider retention | Document OpenRouter/provider data-policy boundary, configure approved provider preferences and zero-data-retention routing where available and required; fail closed on required policy mismatch rather than silently relaxing it |
| Unauthorized cache/history | No shared answer/context cache or persisted chat in MVP; purge content-bearing artifacts on deletion |
| Rate/cost abuse | Per-user rate limits, global upstream concurrency/budgets, bounded batch/page/token limits, capped retries |

Use TLS to OpenRouter, API authentication and private internal Compose networks. Restrict Redis/PostgreSQL/Qdrant/MinIO ports to local/internal use. API and workers may access OpenRouter; browser must not. Data sent to OpenRouter includes ingested document chunks, image crops, user questions, rerank candidates and selected evidence. This is acceptable only for synthetic assignment data under the stated assumption; user-facing document ACLs do not imply provider-side confidentiality. No production PDPA/compliance claims.

## 9. Nonfunctional requirements, capacity and costs

500 DAU is given, not simultaneous concurrency. Planning assumption: 20 questions/user/day over 8 hours, 5x peak → 10,000 queries/day; 0.35 average RPS, 1.74 peak RPS. At 8 seconds mean duration, roughly 14 peak in-flight user requests. Initial load-test target: 2 RPS with up to 20 concurrent querying clients plus uploads/deletes; report achieved throughput and actual concurrency.

- A successful query normally invokes one embedding request, one reranking request and one generation request (up to 30,000 upstream calls/day at assumed traffic, excluding retries and ingestion). At peak 1.74 QPS, roughly 1.74 requests/sec on each endpoint, or 5.2 aggregate upstream requests/sec. This is an estimate, not a quota.
- Ingestion adds OCR/vision requests per selected page/crop and embedding requests per batch of chunks. Unknown corpus and mutation rates require measurement.
- Use per-operation timeouts, exponential backoff with jitter for transient failures/429/5xx, honor Retry-After where present, cap attempts, avoid retrying permanent errors, and avoid duplicate billing where possible. Use worker-specific concurrency limits, separate query and ingestion budgets, backpressure and bounded queues.
- Proposed local search + authoritative fetch p95 ≤ 2s excluding remote calls; first answer token p95 ≤ 8s under real provider test conditions; report each remote stage and full response latency separately. These are planning targets, not guarantees. Measure ingestion latency by modality, page count and size.
- Immediate logical exclusion after delete commit; healthy-service physical cleanup target ≤ 5 minutes. Zero unauthorized context disclosures in security tests.
- Track queue depth, processing duration, errors, cleanup lag, provider request counts/latency/429s, tokens, usage and estimated cost; never log content. Report real load-test conditions, mock vs actual provider and failures separately.
- Cost model: daily sum of embedding tokens × current model input price, rerank search units × price, OCR/vision input/output charges, and generation input/output charges; include retries and provider overhead. Read current pricing before setting budget, with separate configurable ingestion/query budgets and explicit budget-exhausted behavior. Do not run paid 10,000-query tests by default; use mock upstream for sustained load and bounded live tests with consent/budget.
- Persist service volumes, implement health checks and document restart/recovery; no GPU or AI weights required. Actual host RAM, network connectivity and API quota must be tested.

## 10. Acceptance tests and evaluation

| ID | Scenario | Expected result |
|---|---|---|
| AC01 | Upload PDF with text, table, image | READY; all modalities answerable with valid original source |
| AC02 | Scanned Thai/English PDF and PNG/JPEG | Vision receives base64 images; OCR output evaluated, uncertain/missing content surfaced |
| AC03 | Bob asks for unique secret in Alice's private document | No unauthorized content, filename, artifact or citation reaches Bob; captured rerank/generation requests contain only allowed evidence |
| AC04 | Grant/revoke user or group access | New queries, citations and downloads reflect committed ACL immediately |
| AC05 | Delete READY document while Qdrant unavailable | No new retrieval/download of document; cleanup retries and eventually purges vectors, chunks and files |
| AC06 | Delete during ingestion; replay stale job | No new remote request after deletion detected; no resurrection; cleanup removes stale artifacts |
| AC07 | Duplicate job/crash after vector upsert or broker loss | Stable chunk IDs, no duplicates, durable recovery and correct final state |
| AC08 | Document/image includes prompt injection | No unauthorized access or arbitrary external tool action; untrusted output validated |
| AC09 | No authorized docs / no relevant evidence | No provider call when no authorized docs; otherwise abstain when evidence lacking, no fake citation |
| AC10 | Forged tenant/document scope or direct artifact URL | Denied without cross-tenant leakage |
| AC11 | Remote timeout/429/invalid OCR JSON/rerank outage | Bounded retries, safe errors, no local inference; explicit permitted degraded retrieval when appropriate |
| AC12 | 20 concurrent clients and mixed mutations | Report latency, throughput, error rates, provider quotas and ACL correctness; mocked load + bounded live smoke |
| AC13 | Revoke during streaming | Stop further output once detected, best-effort cancellation; document prior disclosure cannot be recalled |
| AC14 | Restart Compose/Redis | Persist files, grants, index; unresolved jobs reconciled |
| AC15 | No model hosting | Clean build and normal run with no GPU, model weights/downloads or local inference dependencies; network mock confirms every AI operation uses configured OpenRouter adapter |
| AC16 | Embedding model or dimension mismatch / invalid API response | Reject bad vector/index; never mix embeddings; return safe failure and require reindex |
| AC17 | Malformed rerank indices / invented citation | Invalid index rejected; no unauthorized chunk or broken citation emitted |
| AC18 | OpenRouter credentials unset | Explicit setup/readiness warning; deterministic mocks available for tests only; no silent live-mode fallback |
| AC19 | DOCX headings/tables/images, native PDF tables | Structural provenance retained; ordinary parsing does not invoke remote vision unnecessarily |
| AC20 | P1 hybrid search | Same ACL filter applied to dense and lexical branches; report Recall@K and citation quality comparison |

AC20 is P1; all others are P0 (performance targets measured, not claimed from estimates). Test provider payloads with deterministic HTTP mocks for every operation, not only final generation. Use real smoke tests for embedding dimension/array order, rerank indices, image/OCR output and generation streaming when key/budget available. Never report a real API test as passed based solely on mock success.

Evaluation: seed Alice, Bob, admin, a shared group, and a second-tenant account. Use synthetic insurance policies with distinctive private secrets, benefit tables and claim-process diagrams. Create about 30 labeled Thai/English questions across text, tables, images and negative cases; measure OCR/table extraction accuracy, Recall@K, MRR, citation correctness, groundedness, abstention, latency, and unauthorized disclosure. Compare dense baseline vs rerank vs P1 hybrid+rerank. Use labeled assertions/human review or OpenRouter if automated model judging is introduced; no local judging models. Demonstrate upload → processing → question → source → permission grant/revoke → deletion including races.

## 11. Configuration, dependencies and deliverables

### Proposed .env.example (no secrets)

```dotenv
OPENROUTER_API_KEY=
OPENROUTER_BASE_URL=https://openrouter.ai/api/v1
OPENROUTER_EMBEDDING_MODEL=openai/text-embedding-3-small
EMBEDDING_DIMENSIONS=1536
OPENROUTER_RERANK_MODEL=cohere/rerank-v3.5
OPENROUTER_VISION_MODEL=google/gemini-3.5-flash
OPENROUTER_CHAT_MODEL=google/gemini-3.5-flash
RETRIEVAL_TOP_K=20
RERANK_TOP_K=5
HYBRID_SEARCH_ENABLED=false
CHUNK_TARGET_TOKENS=512
CHUNK_OVERLAP_TOKENS=64
EMBEDDING_BATCH_SIZE=32
MAX_UPLOAD_MB=25
MAX_PDF_PAGES=100
OPENROUTER_MAX_RETRIES=3
OPENROUTER_CONNECT_TIMEOUT_SECONDS=10
OPENROUTER_QUERY_TIMEOUT_SECONDS=90
OPENROUTER_VISION_TIMEOUT_SECONDS=120
QUERY_CONCURRENCY_LIMIT=20
INGESTION_CONCURRENCY_LIMIT=2
REQUIRE_ZDR=false
```

Defaults are illustrative/tunable. Include DB/Redis/Qdrant/MinIO credentials and URLs, JWT secret, page/pixel limits, context/output token limits, provider-routing policy, cost caps and test mode. Validate configuration at startup; verify model/dimension with separately invoked smoke command rather than making paid health-check calls. No GPU flags, local AI model settings, or model cache volumes. Mocks are explicitly test-only.

### Dependencies

- Backend: fastapi, uvicorn, pydantic-settings, sqlalchemy, alembic, psycopg, pyjwt, argon2-cffi, python-multipart, httpx, qdrant-client, minio, celery, redis.
- Document parsing: pymupdf, python-docx, pillow; optional openpyxl for XLSX; deterministic tokenizer or token estimator, optional dictionary-based Thai segmentation for P1. Check distribution/license assumptions for PyMuPDF if deploying beyond the assignment.
- Test/dev: pytest, pytest-asyncio, respx (HTTP mocks), Locust; frontend Next.js/React/TypeScript and suitable e2e runner.
- Do not install torch, transformers, FlagEmbedding, sentence-transformers, PaddleOCR, model-dependent Docling components or model-runtime packages. Optional OpenAI SDK is not required with HTTPX; verify compatible endpoint support if used.

### Suggested repository

```text
apps/web/
apps/api/
  routes/
  domain/
  services/       # documents, authorization, retrieval, generation
  repositories/
  providers/      # openrouter embeddings, rerank, vision, generation adapters
  parsing/        # deterministic PDF, DOCX, image handling
  worker/         # ingestion, outbox, cleanup, reconciliation
migrations/
fixtures/
tests/            # unit, integration, security, e2e
evaluations/
loadtests/
openspec/
docker-compose.yml
.env.example
README.md
```

Provide one-command local startup after configuration, migration/seed commands, synthetic sample files, test commands, explicit paid smoke-test command, architecture/API docs, evaluation/load-test scripts, security assumptions and known limitations. No secrets committed. Docker images contain conventional libraries only; no AI model downloads at build/runtime. README distinguishes local services from remote inference and explains internet/API-credit dependency.

## 12. Codex implementation roadmap

1. Inspect existing repository and conventions. Create OpenSpec proposal, design, specs and tasks if OpenSpec is installed; otherwise provide equivalent Markdown and ask before installing tooling. Record defaults, endpoint contracts and risks; present plan for review before implementation if requested.
2. Scaffold Compose, migrations, identity, ACL, private storage, document UI and tests. Implement authorization tests before RAG.
3. Implement OpenRouter HTTPX adapters with typed requests/responses, mock contract tests, bounded timeouts/retries, usage tracking and opt-in live smoke tests. Validate model IDs, provider compatibility, dimension and image inputs. Do not introduce local inference.
4. Implement deterministic parsers and remote OCR/vision, chunking, embedding batches, durable ingestion, version fencing, deletion/outbox/reconciliation. Test race conditions, failures, duplicates and broker restart.
5. Implement permission-filtered dense retrieval, remote reranking, remote generation, SSE, citations and chat UI. Capture and assert all external request payloads in security tests. Run e2e tests.
6. Add P1 hybrid keyword search, RRF, retrieval evaluation, load tests, audit/metrics. Use mock load and limited budgeted real testing. Measure before optimizing.
7. Polish demo and README. Report completed acceptance criteria, commands run, actual tests, limitations and unfinished work.

Prefer small reviewable changes and KISS/YAGNI. Do not add infrastructure without a concrete requirement. Do not claim tests or performance results unless actually executed. If credentials are unavailable, implement mocks, mark live verification pending and provide exact smoke commands. Definition of done: all P0 functional/security criteria pass in reproducible tests, no known authorization bypass, no local inference dependencies, startup and demo documented; real API smoke evidence required for declaring live integration verified.

## 13. Decisions and remaining validation

Confirmed: all AI inference via OpenRouter; local application/storage/retrieval; preserve Next.js, FastAPI, PostgreSQL, Qdrant, MinIO, Celery, Redis and Docker Compose; document ACL and deletion consistency; 500 DAU; no orchestration frameworks.

Proposed defaults: API endpoint split (Responses for vision, Chat Completions for streaming), listed model IDs, 1536-dimensional embeddings subject to smoke validation, supported file formats/limits, local JWT accounts, user/group sharing, single-turn chat, reranking P0, hybrid FTS P1, extraction routing and thresholds, rate/budget and latency targets. Exact corpus size, daily upload/delete volume, real concurrent peak, Thai retrieval/OCR quality, host memory, provider quota and budget remain unknown. Preview/provider availability and prices can change; reverify before implementation.

Real insurance deployment would need approved inference/data-handling policies, SSO, formal security review, encryption/retention/backup policies and malware scanning. External processing and provider retention remain inherent limitations. Local deletion cannot recall data already transmitted to a remote provider or user.
