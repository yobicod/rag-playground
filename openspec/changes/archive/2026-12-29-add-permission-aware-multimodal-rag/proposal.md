## Why

The assignment needs a local demonstration that about 500 daily users can ask questions about changing insurance documents without exposing another user's evidence. PRD.md v2.0 governs scope, including what happens when a document disappears between retrieval and answer delivery.

## What Changes

- Establish tenant isolation and owner-controlled user/group sharing before enabling search. Exercise direct URLs and outbound requests in security tests.
- Process synthetic PDF, DOCX, PNG and JPEG files asynchronously with explicit disclosure, recoverable jobs, source locations and a single publication boundary.
- Route every inference operation through server-side OpenRouter. Keep parsing, storage, similarity search and orchestration local.
- Exclude deleted content at commit and verify eventual removal even across retries, crashes and stale writes.
- Stream single-turn Thai and English answers with validated citations. Measure extraction, ranking and abstention with labeled evidence.
- Target AC01–AC19 first. Stage AC20, PostgreSQL keyword fusion, expanded metrics, audit UI and comparative reporting separately as P1. Keep mixed-load evidence in P0 per AC12. Defer P2 and production compliance.

## Capabilities

### New Capabilities

- `document-access` — identity, scoped grants, private document API and library.
- `openrouter-inference` — typed, bounded external inference and index compatibility.
- `multimodal-ingestion` — durable extraction, provenance and publication.
- `document-deletion` — terminal exclusion, writer coordination and verified cleanup.
- `grounded-retrieval` — filtered ranking, evidence handling, and streaming.
- `demo-operations` — repeatable deployment, observability and assessment.

### Modified Capabilities

None. The baseline contains no capability specs.

## Impact

Introduce the PRD §7 HTTP and SSE surface, Next.js client, FastAPI monolith and Celery processes sharing Python code. Compose hosts PostgreSQL, Redis, MinIO and Qdrant. External inference requires network access, credentials and budget. Local deletion cannot recall prior disclosures. No local models, orchestration frameworks, additional services or existing data migrations are required.
