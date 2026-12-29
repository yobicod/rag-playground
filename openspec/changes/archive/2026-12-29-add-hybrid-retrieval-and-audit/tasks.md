## 1. P1 after separate review

- [x] 1.1 Add opt-in PostgreSQL FTS, deterministic Thai segmentation and RRF. Verify default-off behavior, concurrent backfill, lexical-only access, revocation, stale versions, deletion and rollback (AC20).
- [x] 1.2 Compare dense, reranked and hybrid plus reranked retrieval on identical labels. Report Recall@K, MRR, citation quality, disclosures, latency and Thai exact-term failures. Repeat mixed mock load and review results before changing defaults.
- [x] 1.3 Review the proposed tenant administrator role, extend operational reporting and add the restricted audit UI. Test direct API denial, tenant isolation, content redaction, failure counts and cleanup lag.
