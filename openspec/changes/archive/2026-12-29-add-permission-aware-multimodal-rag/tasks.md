## 1. P0 foundation after approval

- [x] 1.1 Scaffold Next.js and the shared FastAPI/Celery package with pinned dependencies and secret-free configuration. Verify a clean CPU build and dependency audit (AC15).
- [x] 1.2 Configure Compose private networks, persistent stores, bounded processes and health endpoints. Verify one-command startup, port isolation and free health probes.
- [x] 1.3 Create §6 migrations, indexes and synthetic identity/group CLI. Test migration on an empty database and rejection of cross-tenant foreign keys.

## 2. P0 authorization before retrieval

- [x] 2.1 Implement login/logout/me, session checks, CSRF and rate limits. Test expired, forged, disabled and revoked sessions.
- [x] 2.2 Implement shared read and owner predicates, principal lookup and grant routes. Run the owner, user, group, admin and foreign-tenant matrix (AC04, AC10).
- [x] 2.3 Add acknowledged upload, validation, private storage, transactional document/outbox creation and compensation. Verify 202, rejection, quarantine and orphan recovery.
- [x] 2.4 Implement paginated library, metadata, download and artifact routes. Assert inaccessible IDs return 404 and no counts, names or bytes leak (AC03, AC10).
- [x] 2.5 Build login, upload disclosure, library, sharing and viewer UI. Pass keyboard and responsive browser tests for grant and revoke before adding RAG.

## 3. P0 OpenRouter boundary

- [x] 3.1 Implement HTTPX configuration, routing policy, timeouts, rate and budget controls and redaction. Verify denial of unapproved egress, missing credentials and exhausted budgets (AC11, AC15, AC18).
- [x] 3.2 Implement typed embeddings and rerank contracts. Test reordered arrays, unsupported batching, invalid vectors and hostile result mappings (AC16, AC17).
- [x] 3.3 Implement Responses vision validation and Chat Completions stream parsing. Replay invalid output, usage, cancellation and partial failure fixtures (AC08, AC11).
- [x] 3.4 Provide opt-in capped smoke command. Verify a no-key run makes no calls. With credentials and approved budget record all four live contracts or explicitly mark pending.
- [x] 3.5 Add registry, cosine collection bootstrap and readiness checks. Verify dimension and model mismatch block use with test-only fixtures and require smoke evidence for live bootstrap.

## 4. P0 ingestion and deletion

- [x] 4.1 Implement durable dispatcher, leases, retries and reconciliation. Verify broker loss, duplicate delivery and worker expiry with real local stores (AC07, AC14).
- [x] 4.2 Add conditional state changes, advisory writer coordination, owner delete, cleanup event and audit. Prove commit exclusion and atomic rollback (AC05, AC06).
- [x] 4.3 Implement purge, verification, redrive and tombstone sweeps. Inject storage outages and late writes and verify eventual absence across versions and collections.
- [x] 4.4 Implement isolated PDF parsing, rasterization and visual routing. Check mixed, scanned and ambiguous fixture output and resource limits (AC01, AC02).
- [x] 4.5 Add DOCX and image processing, crop handling and remote extraction checks. Verify source order, uncertainty and blocked external relationships (AC02, AC19).
- [x] 4.6 Normalize structural chunks and persist complete manifests. Compare provenance, overlaps, table headers and replay identities with fixture expectations.
- [x] 4.7 Wire bounded embedding, acknowledged upsert, READY and owner retry. Run deletion barriers, crash replay and partial publication tests (AC05–AC07).
- [x] 4.8 Implement controlled generation rebuild and switch. Verify concurrent deletion, rollback checks and no mixed vectors (AC16).
- [x] 4.9 Connect status polling, safe failure, retry and delete UI. Verify owner and reader actions through processing and removal.

## 5. P0 grounded chat

- [x] 5.1 Implement authorized scope, question embedding, exact version filters and canonical joins. Test forged results, empty lists and private decoys (AC03, AC09, AC10).
- [x] 5.2 Add revalidated reranking, bounded context, degraded mode and abstention. Capture outbound requests around revocation and verify no forbidden evidence (AC03, AC04, AC11).
- [x] 5.3 Implement grounded prompts, buffered SSE, citation validation and cancellation. Pass injection, split marker, authority outage and midstream revocation tests (AC08, AC13, AC17).
- [x] 5.4 Build single-turn chat with source navigation, cancellation and safe states. Demonstrate upload through cited answer, sharing, revocation and deletion in browser tests.

## 6. P0 evidence and handoff

- [x] 6.1 Prepare bilingual fixtures and runner and record the [pre-fix baseline](../../../../evaluations/results/live-summary.md) for extraction, dense and reranked retrieval, abstentions and disclosures.
- [x] 6.2 Instrument redacted timing, cost and cleanup counters. Run mixed Locust and restart tests and publish measured results separate from any live smoke (AC12, AC14).
- [x] 6.3 Document configuration, startup, migrations, seeds, API, security boundaries, demo, recovery and test commands. Reproduce from clean volumes and record AC01–AC19 outcomes and pending live checks.
- [x] 6.4 Replay saved table misses locally and recover authorized table evidence within the existing rerank budget. Verify tenant, version, index and revocation behavior with mocked inference.
- [x] 6.5 Verify wrapped figure citations with mocked streaming. Preserve rejection of unknown sources and uncited claims. Record what the saved traces establish and what needs future live verification.

Post-fix live evaluation is deferred to [the outstanding checks](../../../../evaluations/pending-live.md). P1 moved to the separate add-hybrid-retrieval-and-audit proposal.
