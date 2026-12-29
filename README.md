# rag-playground

## Policy Library

A local permission-aware workspace for synthetic insurance documents. PostgreSQL governs document access and lifecycle. Qdrant stores vectors and identifiers. MinIO stores private files. Redis transports Celery work, with durable intent and replay state in PostgreSQL. OpenRouter performs all inference.

## Architecture

![Policy Library system architecture](docs/system-architecture.svg)

[Open the editable architecture diagram](docs/system-architecture.drawio) · [Explore all project diagrams](docs/README.md)

## Start the local stack

1. Copy `.env.example` to `.env`. Generate unique database, object-storage and JWT credentials. Use a URL-safe database password of random alphanumeric characters for the composed connection URL and a JWT secret of at least 32 characters. Keep `.env` private.
2. Run `docker compose up -d --build`. The migration service upgrades PostgreSQL before FastAPI starts. The first build compiles a pinned MinIO community release.
3. Run `docker compose exec api python -m apps.api.seed` and enter a synthetic demo password of at least 12 characters. Sign in at [localhost:3000](http://localhost:3000) with `alice@example.test` or `bob@example.test`. `admin@example.test` has administrative identity without automatic document access. `isolated@example.test` belongs to a separate tenant.
4. To enable inference, review OpenRouter model availability, routing and prices. Set the key and separate positive daily query and ingestion budget caps in microdollars. A cap of zero disables that lane. Recreate the stack with `docker compose up -d`.
5. Use the synthetic live smoke command to validate the four operations and create the initial collection. It can spend credit.

   ```sh
   docker compose exec api python -m apps.api.indexes --confirm-paid --create-index
   ```

The only published port is loopback port 3000. For HTTPS set `COOKIE_SECURE=true` and set `WEB_ORIGIN` to the exact browser origin. Default HTTP cookie settings are for localhost. Only upload synthetic material. Image crops, extracted passages, questions and selected evidence are sent to OpenRouter for configured operations. Mandatory ZDR currently fails closed while endpoint-level enforcement is unverified. Budget reservations are conservative and include retries. Calibrate configured per-attempt reserves against provider pricing before enabling paid traffic.

## Demo

Upload a generated PDF, DOCX, PNG or JPEG. Wait for READY, ask a question and open a citation. As Alice, grant Bob or Claims read access and verify Bob can download. Revoke the grant and verify the next request is denied. Delete as owner to remove access immediately. Check cleanup independently in PostgreSQL and inspect logs with `docker compose logs --tail 50 dispatcher worker`. Log messages identify failure classes or job IDs without source text.

Administrators can open **Operational audit** to inspect tenant-local ingestion and cleanup. See [Hybrid retrieval and audit](docs/p1-hybrid-and-audit.md) for the optional search flag, backfill and measured results.

The workspace has no persisted chat history. A deletion applies immediately to new authorized access. Cleanup targets active local stores. Already delivered bytes, provider retention and backups have independent lifecycles.

## Tests

```sh
uv sync --locked
uv run pytest -q
cd apps/web && npm ci && npm run build
```

Run the API acceptance smoke inside a disposable Compose project with no OpenRouter key. It creates isolated synthetic tenants and checks real PostgreSQL, Redis and MinIO.

```sh
docker compose exec -T api python - < tests/compose_acceptance.py
```

`fixtures/generate.py` creates a synthetic corpus with labels. `evaluations/report.py` scores recorded JSONL observations against labels. See the OpenSpec testing strategy for the evidence schema and release checks. `loadtests/locustfile.py` is for a separately configured test stack with upstream mocks. Keep sustained traffic away from a live API key.

## Model changes and recovery

Before rebuilding, configure the new embedding model and dimension and recreate API/worker/dispatcher. Readiness blocks the incompatible generation. Run `docker compose exec api python -m apps.api.indexes --confirm-paid --rebuild-index`. Generation activation is conditional on complete coverage of current READY documents. Deletion continues across all registered collections. A failed rebuild leaves the prior generation registered. Restore the previous settings only if the prior generation is still active. After activation, use another verified rebuild to move back to a previous model.

Recreate failed containers with `docker compose up -d` while preserving volumes. The dispatcher republishes unresolved jobs, including after Redis loss. Keep the PostgreSQL, MinIO and Qdrant volumes and avoid deleting volumes as part of a restart. See [PRD v2.0](PRD.md) and the [approved design](openspec/changes/archive/2026-12-29-add-permission-aware-multimodal-rag/design.md) for the API and invariants.

### Test-only provider stack

The override in `tests/compose.load.yaml` mounts an isolated mock provider and refuses real OpenRouter credentials. Start a separate project and supply a synthetic-only password. Use the same test password for `SYNTHETIC_LOAD_PASSWORD` and `LOADTEST_PASSWORD`.

```sh
WEB_ORIGIN=http://localhost:3011 docker compose -p policy-rag-load -f compose.yaml -f tests/compose.load.yaml up -d --build web
LOADTEST_ORIGIN=http://localhost:3011 LOADTEST_MOCK_STACK=1 uv run locust -f loadtests/locustfile.py --headless -u 20 -r 5 -t 45s --host http://localhost:3011
```

In `apps/web`, run `npx playwright test` with `POLICY_BROWSER_PASSWORD` set to the seeded demo password. Set `POLICY_BROWSER_URL` for an alternate port and `POLICY_BROWSER_WITH_INFERENCE=1` only for a configured inference or mock stack. Playwright uses its own browser by default. Set `POLICY_CHROME_BINARY` to use an installed Chrome.

Use `docker compose exec api python -m apps.api.accounts --help` for group membership and account activation. If a failed reindex command exits before it can retire its stage, run `docker compose exec api python -m apps.api.indexes --discard-staging` after confirming the rebuild process has exited. Historical staging collections remain covered by deletion sweeps.

See [verification results](openspec/changes/archive/2026-12-29-add-permission-aware-multimodal-rag/verification.md) for tested conditions and pending acceptance evidence.

### Held-out bilingual evaluation

Run `evaluations.live --confirm-paid` in an isolated Compose project with an
empty database and an explicit provider budget. Mount `evaluations` and
`fixtures` read-only under `/app` in the API container and run the module with
`python -m evaluations.live`. The runner imports generated fixtures only, uses
two synthetic identities, and stops on a private-document leak. Its
`OBSERVATION` JSON records contain synthetic answers and source ranks. Remove the
prefix to score those records with `evaluations.report --split held_out`.
Use `--ranking dense` for the dense baseline and `--ranking ranked_sources` for
the reranked result. `evaluations.scans --confirm-paid` checks the two
synthetic scan pages independently.
