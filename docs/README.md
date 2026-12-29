# Policy Library architecture

[Open the system architecture in draw.io](system-architecture.drawio) for an overview of the application, background processing, private storage and external inference. The shared OpenRouter adapter runs inside the API and worker processes. The storage boundary groups three services, each accessed directly by the relevant application code.

The [SVG export](system-architecture.svg) is displayed in the project README. Regenerate it from the draw.io source when the architecture changes.

See [Hybrid retrieval and audit](p1-hybrid-and-audit.md) for rollout, verification and operational details.

See the [release tests and AC01–AC20 matrix](release-tests.md) for the isolated verification command, coverage and remaining live checks.

## Database

[Open the PostgreSQL ER diagram](database-erd.drawio) for all 14 tables and 84 columns at Alembic revision 0005. The overview shows primary keys, foreign keys, unique constraints, types, nullability and cardinality. Match each F-number to the second tab for ordered column pairs and delete rules across all 16 foreign keys. Update both tabs when the schema changes.

## Feature sequences

[Open all 28 diagrams](feature-sequences.drawio) in draw.io, or choose an individual file below. Each tab uses editable shapes and connectors. Read downward. Solid arrows show requests or actions, dashed arrows show replies and events. Blue bands describe stages and amber bands describe exceptions or alternate paths.

These diagrams describe the P0 workflows and the P1 additions. Browser traffic passes through Next.js. Protected requests require a current session, tenant checks and applicable document permissions. Mutations require an origin check. OpenRouter calls use the server adapter. See [current requirements](../openspec/specs/) for scope.

## Identity

- [Sign in](01-sign-in.drawio) · [Implementation](../apps/api/auth.py)
- [Session and sign out](02-session-and-sign-out.drawio) · [Implementation](../apps/api/auth.py)
- [Account administration](03-account-administration.drawio) · [Implementation](../apps/api/accounts.py)
- [Group membership](04-group-membership.drawio) · [Implementation](../apps/api/accounts.py)

## Document library

- [Library and status polling](05-library-and-status-polling.drawio) · [Implementation](../apps/api/documents.py)
- [Upload document](06-upload-document.drawio) · [Implementation](../apps/api/documents.py)
- [Preview and citation artifacts](07-preview-and-citation-artifacts.drawio) · [Implementation](../apps/api/documents.py)
- [Download original](08-download-original.drawio) · [Implementation](../apps/api/documents.py)
- [Grant read access](09-grant-read-access.drawio) · [Implementation](../apps/api/permissions.py)
- [Revoke read access](10-revoke-read-access.drawio) · [Implementation](../apps/api/permissions.py)

## Processing

- [Dispatch and recovery](11-dispatch-and-recovery.drawio) · [Implementation](../apps/api/dispatch.py)
- [Multimodal extraction](12-multimodal-extraction.drawio) · [Implementation](../apps/api/jobs.py)
- [Embedding and indexing](13-embedding-and-indexing.drawio) · [Implementation](../apps/api/jobs.py)
- [Retry ingestion](14-retry-ingestion.drawio) · [Implementation](../apps/api/documents.py)

## Questions

- [Scoped retrieval and reranking](15-scoped-retrieval-and-reranking.drawio) · [Implementation](../apps/api/chat.py)
- [Cited answer streaming](16-cited-answer-streaming.drawio) · [Implementation](../apps/api/chat.py)
- [Revocation during streaming](17-revocation-during-streaming.drawio) · [Implementation](../apps/api/chat.py)
- [Hybrid candidate fusion](25-hybrid-candidate-fusion.drawio) · [Implementation](../apps/api/chat.py)

## Deletion

- [Delete document](18-delete-document.drawio) · [Implementation](../apps/api/documents.py)
- [Verified physical cleanup](19-verified-physical-cleanup.drawio) · [Implementation](../apps/api/jobs.py)

## Operations

- [Storage reconciliation](20-storage-reconciliation.drawio) · [Implementation](../apps/api/reconcile.py)
- [Provider budgets and concurrency](21-provider-budgets-and-concurrency.drawio) · [Implementation](../apps/api/budget.py)
- [Embedding index migration](22-embedding-index-migration.drawio) · [Implementation](../apps/api/reindex.py)
- [Liveness and readiness](23-liveness-and-readiness.drawio) · [Implementation](../apps/api/main.py)
- [Tenant operational audit](24-tenant-operational-audit.drawio) · [Implementation](../apps/api/audit.py)
- [Lexical backfill](26-lexical-backfill.drawio) · [Implementation](../apps/api/backfill_lexical.py)
- [Retrieval comparison](27-retrieval-comparison.drawio) · [Implementation](../evaluations/live.py)
- [Index bootstrap](28-index-bootstrap.drawio) · [Implementation](../apps/api/indexes.py)
