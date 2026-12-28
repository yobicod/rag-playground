## ADDED Requirements

### Requirement: Optional hybrid retrieval (P1)
The system SHALL keep keyword fusion disabled by default and apply identical authorization and freshness rules when enabled.

#### Scenario: Lexical comparison
- **WHEN** hybrid mode ranks Thai or English exact terms
- **THEN** deduplicated fused results are reranked and compared with dense and dense plus rerank for recall and citation correctness.

#### Scenario: Lexical-only private hit
- **WHEN** a keyword matches a foreign, ungranted, revoked, deleted, stale or out-of-scope chunk
- **THEN** that chunk is excluded before the keyword limit and never reaches fusion, provider inputs or citations. Physical cleanup removes indexed terms with the chunk.

#### Scenario: Comparable evidence
- **WHEN** the three ranking modes run on the same labeled queries, permissions, corpus and context budget
- **THEN** the report separates Recall@K, MRR, citation correctness, latency, disclosures and Thai exact-term failures by mode and distinguishes mocked from live evidence.
