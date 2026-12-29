#!/usr/bin/env bash
# Run from the repository root. Only the random project created here is removed.
set -euo pipefail
unset DATABASE_URL COMPOSE_FILE POLICY_BROWSER_WITH_INFERENCE POLICY_TEST_HTTP
export HYBRID_SEARCH_ENABLED=false COOKIE_SECURE=false REQUIRE_ZDR=false
export PYTHONOPTIMIZE=0
export OPENROUTER_API_KEY='' QUERY_DAILY_BUDGET_MICROUSD=0 INGESTION_DAILY_BUDGET_MICROUSD=0
export WEB_ORIGIN=http://localhost:3019 POLICY_BROWSER_URL=http://localhost:3019
export EMBEDDING_DIMENSIONS=3
random_value() { openssl rand -hex 24; }
project="rag-test-$(openssl rand -hex 6)"
POSTGRES_PASSWORD=$(random_value)
MINIO_ROOT_PASSWORD=$(random_value)
JWT_SECRET=$(random_value)
POLICY_BROWSER_PASSWORD=$(random_value)
export POSTGRES_PASSWORD MINIO_ROOT_PASSWORD JWT_SECRET POLICY_BROWSER_PASSWORD
files=(-f compose.yaml)
case "${1:-}" in
  --load-only)
    files+=(-f tests/compose.load.yaml)
    export SYNTHETIC_LOAD_PASSWORD="$POLICY_BROWSER_PASSWORD" LOADTEST_PASSWORD="$POLICY_BROWSER_PASSWORD"
    export LOADTEST_ORIGIN="$WEB_ORIGIN" LOADTEST_MOCK_STACK=1
    ;;
  "") ;;
  *) echo "Usage: bash tests/release.sh [--load-only]" >&2; exit 2 ;;
esac
stack() {
  docker compose --env-file /dev/null -p "$project" "${files[@]}" -f tests/compose.release.yaml "$@"
}
cleanup() { stack down -v --rmi local; }
trap cleanup EXIT
if [[ ${1:-} == --load-only ]]; then
  stack up --build -d --wait web
  uv run --frozen locust -f loadtests/locustfile.py --headless -u 20 -r 5 -t 45s --host "$WEB_ORIGIN"
  exit
fi
(cd apps/web && npm run typecheck)
uv run --frozen python -m evaluations.structural
for ranking in dense ranked_sources; do
  uv run --frozen python -m evaluations.report fixtures/labels.jsonl \
    evaluations/results/live-observations.jsonl --split held_out --ranking "$ranking"
done
stack build web api worker dispatcher migrate minio
stack up --no-build -d --wait web
stack exec -T api python - < tests/compose_rag.py
stack exec -T api python - < tests/compose_p1.py
port=$(stack port postgres 5432)
DATABASE_URL="postgresql+psycopg://policy:$POSTGRES_PASSWORD@$port/policy" uv run --frozen pytest -q
stack exec -T -e POLICY_BROWSER_PASSWORD api python -c 'import asyncio,os; from apps.api.seed import seed; asyncio.run(seed(os.environ["POLICY_BROWSER_PASSWORD"]))'
restart_test() { stack exec -T -e POLICY_BROWSER_PASSWORD api python - "$@" < tests/compose_restart.py; }
ids=$(restart_test prepare)
stack down
stack up --no-build -d --wait web worker dispatcher
read -r surviving deleted <<< "$ids"
restart_test verify "$surviving" "$deleted"
stack exec -T api python - < tests/compose_acceptance.py
(cd apps/web && ./node_modules/.bin/playwright test)
