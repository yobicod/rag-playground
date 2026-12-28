## Why

PRD v2.0 AC20 calls for measuring whether keyword matches improve Thai and English policy lookup without weakening document access. Operators also need a restricted view of failures and pending cleanup. This P1 proposal awaits separate review.

## What Changes

- Add opt-in PostgreSQL full-text search and reciprocal rank fusion before the existing reranker. Preserve the P0 default.
- Compare dense, dense plus reranking, and hybrid plus reranking on identical labels and repeat mixed-load checks.
- Extend redacted operational reporting and add a tenant-scoped audit view.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `grounded-retrieval` — optional keyword search with equivalent authorization and AC20 comparisons.
- `demo-operations` — restricted audit access and operational metrics.

## Impact

Affects canonical chunk indexing and deletion, retrieval, evaluation scripts, administrative API and UI. Use existing services and OpenRouter only for inference. No implementation or paid evaluation is authorized by this proposal.
