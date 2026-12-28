## Context

Policy codes and Thai terms may be missed by dense ranking. The P0 evaluation also found answer errors when the right source was retrieved. Measure retrieval and generation separately.

## Goals / Non-Goals

Test AC20 and give administrators a redacted view of operational failures. Keep P0 defaults, existing infrastructure and the OpenRouter boundary. No local models or new search service.

## Decisions

Use PostgreSQL simple FTS with a GIN index on canonical chunks. Apply identical deterministic dictionary segmentation at ingestion and query time for Thai. Filter by tenant, actor grants, scope, READY state, version and active index before LIMIT. Fuse by chunk ID using the sum of 1/(60 + one-based rank) across branches. Recheck eligibility before reranking, generation and streaming.

Use existing audit events and stage timings. Restrict the API and UI to tenant administrators, derive tenant from the session and allowlist metadata fields. This proposed role grants no document access. Follow DESIGN.md for the view.

## Risks / Trade-offs

Segmentation can split exact codes. Compare failures by language on fixed labels before considering a lexical fallback. Measure index overhead and p95 under mixed mock traffic. Fail closed on authorization uncertainty. A lexical outage may use the existing authorized dense path only.

## Migration Plan

Backfill current chunks in batches with the feature off. Check concurrent deletion and purge of derived terms. Enable only for comparison, then disable to roll back. Remove the index and derived fields after readers stop using them.

## Open Questions

Confirm the audit audience and review measured quality and latency before changing defaults. Any live comparison requires separate spending approval.
