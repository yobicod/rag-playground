# rag-playground project handoff

The [GitHub repository](https://github.com/yobicod/rag-playground) uses `main`. The initial commit contains this handoff and [README.md](README.md). The implementation, tests and OpenSpec links below refer to the local workspace until those files are published.

[PRD.md v2.0](PRD.md) is the source of truth for requirements. [DESIGN.md](DESIGN.md) guides the UI. P0 was archived on 2026-12-29 under the spec-driven schema. Six [main specifications](openspec/specs) contain 16 P0 requirements. See its [task checklist](openspec/changes/archive/2026-12-29-add-permission-aware-multimodal-rag/tasks.md) and [verification record](openspec/changes/archive/2026-12-29-add-permission-aware-multimodal-rag/verification.md). The archived checklist covers 31 P0 tasks including baseline reporting. Live acceptance remains partial.

## Implemented

- Built a CPU-only Compose stack with Next.js, FastAPI, PostgreSQL, Celery, Redis, Qdrant, and private MinIO storage. The UI supports login, the document library, upload, sharing, previews, deletion, and cited chat.
- Implemented tenant isolation, document-level grants and revocation, and authorization checks before retrieval, provider submission, and streaming each answer segment.
- Added durable multimodal ingestion, versioned embedding indexes, verified deletion, and recovery from duplicate delivery, worker interruption, and broker loss.
- Routed all inference through the server-side OpenRouter adapter. The live smoke passed embeddings, reranking, vision, and streamed generation. The adapter accepts the observed upstream alias `text-embedding-3-small` only for the configured `openai/text-embedding-3-small` model and verified 1,536-dimensional vectors.
- Added a bounded table lookup within authorized document versions already returned by dense retrieval. It reuses the query vector and existing indexes. The figure path now buffers wrapped citations and normalizes recognized bracket formats before emitting validated citations.

## Verification

- All 39 pytest cases passed across the host suite and a separate migrated PostgreSQL run. Type checking, production build, five Playwright tests, structural extraction, access, restart and mocked RAG checks passed. The separate Compose regression passed against real local stores with mocked inference, the provider key unset, and disposable stores. Strict OpenSpec validation passed.
- The offline replay recovered the labeled table in all six held-out abstention cases. The Compose regression verified a cited table answer after a forced dense miss, a wrapped figure citation, and that a revoked table grant blocks reranking.
- Earlier browser tests passed the upload, preview, cited answer, sharing, revocation, and deletion flow. The archive mock run recorded 2.11 chats per second with 20 users, zero failures across 117 requests and 1.4 seconds p95 chat latency. The disposable stack was removed. Strict validation passed for six main specs and the P1 proposal.
- The [saved live evaluation](evaluations/results/live-summary.md) is the baseline from before the offline fixes. It recorded zero unauthorized disclosures, six held-out table abstentions, and three held-out figure response errors. The saved traces did not retain raw failed figure responses.

## Remaining work and constraints

- Task 6.1 records the pre-fix baseline. Follow the [pending live evaluation checklist](evaluations/pending-live.md) for table and figure fixes and corrected Thai OCR. The local regressions establish behavior under mocks. Live answer quality after the fixes is unmeasured.
- The [P1 proposal](openspec/changes/add-hybrid-retrieval-and-audit/proposal.md) awaits separate approval. All three tasks remain unimplemented.
- Use local tests and mocked inference. The user explicitly requested no more paid OpenRouter calls. Keep credentials out of logs and committed files. The workspace `.env` was left unchanged.
- See the [README](README.md) for startup, test commands, and recovery procedures. Keep provider keys unset and budgets at zero in local regression stacks.
