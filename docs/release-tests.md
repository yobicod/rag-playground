# Release tests

Run `bash tests/release.sh` from the repository root. Allow a few minutes for the builds, migration, restart and browser checks. Prerequisites are uv, OpenSSL, Docker Compose with `!override` support, Node, installed dependencies in `apps/web` and Playwright Chromium. Set `POLICY_CHROME_BINARY` to use an installed Chrome executable. Leave localhost port 3019 and the test bridge range `10.231.219.0/24` free.

The [runner](../tests/release.sh) ignores the project .env for Compose, generates temporary credentials and starts a randomly named project with a blank provider key and both budgets at zero. The RAG and P1 scripts use synthetic credentials and simulated reservations only with HTTP mocks. The [test override](../tests/compose.release.yaml) publishes PostgreSQL on a random loopback port for the schema test. The runner removes its own containers, volumes and local images on exit.

The runner checks TypeScript, bilingual structures and saved observations, builds the stack, then exercises retrieval and audit before starting competing workers. It runs pytest against migrated PostgreSQL, seeds demo users, queues cleanup, restarts the stack with workers and checks recovery. HTTP acceptance and Playwright run last. A nonzero exit means the run is incomplete or failed. The historical scoring commands print measurements and do not gate release quality.

Run `bash tests/release.sh --load-only` separately for a 45-second Locust exercise with 20 synthetic users, uploads, deletes and questions. This mode starts the [mock server](../tests/mock_load_server.py) with a fixed answer. Each chat must emit sources, the expected cited claim and a terminal event without a private marker or error. Results describe the mock stack only. Both commands reserve the same port and bridge range, so run them sequentially.

## Acceptance matrix

Each row traces a [PRD section 10](../PRD.md) scenario to its main checks. Python filenames below are relative to [tests](../tests/). Browser specs live in [apps/web/tests](../apps/web/tests/). The [OpenSpec requirements](../openspec/specs/) define expected behavior.

| ID | Test or evidence | Expected result and evidence limits |
| --- | --- | --- |
| AC01 | compose_rag.py, test_chat_evidence.py | Mixed PDF publishes searchable evidence. Recovered tables and wrapped figure citations use authorized sources. Live accuracy remains open. |
| AC02 | test_parsing.py, test_openrouter.py, evaluations.structural | Scans and images reach vision as inline data. Validate structured responses. Corrected Thai OCR needs live evidence. |
| AC03 | compose_rag.py, test_answer_safety.py | Exclude private markers and foreign or stale vector hits before sending content. |
| AC04 | compose_acceptance.py, library.spec.ts | User and group grants are idempotent. Readers cannot reshare, retry, revoke or delete. Revocation removes access. |
| AC05 | compose_rag.py | Deny reads during cleanup failure and verify purge after recovery. The READY purge and vector outage use separate fixtures. |
| AC06 | compose_rag.py | Deletion during processing wins over a late worker. Reconciliation removes late objects. |
| AC07 | compose_rag.py, compose_restart.py | Replay stale deliveries and expired leases without resurrection. Recover pending cleanup after restart. |
| AC08 | test_answer_safety.py, test_chat_evidence.py | Keep instructions in untrusted evidence and reject invented references. Model behavior under injection remains a live evaluation question. |
| AC09 | test_answer_safety.py, chat.spec.ts | Empty scope avoids inference. Weak evidence abstains and clears earlier citations. |
| AC10 | test_api_boundaries.py, test_tenant_schema.py, compose_acceptance.py, compose_p1.py | Reject missing sessions, invalid origins, foreign principals and cross-tenant access. Restrict audit to the current tenant's administrators. |
| AC11 | test_openrouter.py, test_budget.py, test_answer_safety.py | Retry transient failures with fresh guards, enforce zero budgets and explicitly mark dense fallback. |
| AC12 | [Locust workload](../loadtests/locustfile.py), [prior mock results](p1-hybrid-and-audit.md) | Separate manual capacity exercise. Measure throughput, errors, latency and access under mixed traffic. Use the load-only mode for fresh mock results. Live quotas remain unmeasured. |
| AC13 | compose_rag.py, test_answer_safety.py, chat.spec.ts | Recheck authorization before output, close upstream on cancellation and clear the browser answer on revocation. Previously delivered text may already have been read. |
| AC14 | compose_restart.py | Surviving downloads, grants and the active collection persist. Pending deletion completes. |
| AC15 | Docker builds, test_openrouter.py | Exercise CPU startup and mocked adapter requests for all operations. Builds may reuse cached layers. |
| AC16 | test_openrouter.py, compose_rag.py | Reject malformed vectors and model mismatch. Rebuild and switch embedding generations. |
| AC17 | test_openrouter.py, test_chat_evidence.py, chat.spec.ts | Reject invalid rank mappings and unknown citations. Clear partial output on malformed events. |
| AC18 | test_phase1.py, compose_acceptance.py | Missing key causes an explicit readiness failure while liveness remains healthy. |
| AC19 | test_parsing.py, test_chunks.py, evaluations.structural | Preserve source locations, document order, table headings and bilingual numeric cells. |
| AC20 | test_lexical.py, compose_p1.py, test_evaluation_report.py | Verify shared authorization, exact terms, fusion, backfill races and comparison scoring. See [comparison procedure](p1-hybrid-and-audit.md) for a separate three-mode experiment. |

Additional checks cover upload size and archive boundaries, storage outages and ambiguous commits in `test_upload_contract.py`. The browser suite includes desktop and mobile layouts, keyboard login, sharing, audit visibility and chat recovery.

## Verification on 2026-12-29

- 127 pytest cases passed with PostgreSQL enabled and no skips. Six dependency deprecation warnings were reported.
- All nine Playwright cases passed in Chrome. TypeScript and the application builds passed.
- Real PostgreSQL, Redis, MinIO and Qdrant checks passed for HTTP access, mock RAG, hybrid search, audit, deletion and restart recovery.
- Structural checks passed for 30 numeric cells and 15 source structures across English and Thai. Both saved ranking reports matched 22 held-out observations to 22 labels.
- The first mock run completed 119 requests without a delete. After adding an upload and delete to the first synthetic account's first question, the 45-second run with 20 users completed 128 requests (20 logins, 100 chats, six uploads and two deletes). Locust reported 2.27 chats/s, 1.9 s chat p95 and zero failures, including no private-marker detections. Hybrid retrieval was off. This short mock sample cannot predict live latency or quotas.
- All six OpenSpec specifications passed strict validation. No paid requests were made.

## Release decision

Use the [saved baseline](../evaluations/results/live-summary.md) for historical context. Replaying those observations cannot demonstrate that changes improved generated answers. Keep the [pending live checklist](../evaluations/pending-live.md) open for tables, figures, corrected Thai scans and negative controls. Live work requires separate authorization and a budget.
