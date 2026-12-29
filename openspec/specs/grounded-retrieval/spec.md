# grounded-retrieval Specification

## Purpose

Answer single-turn Thai and English questions using only currently authorized sources.

## Requirements

### Requirement: Restricted search
The system SHALL intersect optional scope with current authorized READY versions and filter every search by tenant, allowed documents, versions and index.

#### Scenario: Empty scope
- **WHEN** the supplied list is empty or no permitted READY documents remain initially
- **THEN** the response abstains with zero provider calls. Omitting the list selects all permitted READY documents.

#### Scenario: Untrusted matches
- **WHEN** a candidate references stale or foreign data
- **THEN** authoritative checks exclude it before canonical content fetch, ranking or display.

#### Scenario: Dense results omit a table from a matching policy
- **WHEN** a supported table question retrieves authorized passages from a relevant document
- **THEN** a bounded table lookup using the same query embedding can add table passages from those retrieved document versions and the active index. The usual authorization checks apply before reranking and generation.

### Requirement: Evidence selection
The system SHALL recheck candidate access immediately before reranking and selected evidence before generation, including retries. Authorization failure SHALL stop processing.

#### Scenario: Lost grant
- **WHEN** a grant disappears between search and submission
- **THEN** revoked content is withheld and insufficient remaining evidence leads to abstention.

#### Scenario: Ranking outage
- **WHEN** reranking is temporarily unavailable
- **THEN** only revalidated filtered order may be used with explicit degraded status and sufficient evidence.

#### Scenario: Weak evidence
- **WHEN** no relevant passage supports the question
- **THEN** the answer abstains without invented sources.

### Requirement: Safe streaming
The system SHALL stream bounded answers via POST SSE with safe sources, deltas and terminal done or error, treating documents as untrusted data and validating references against authorized evidence.

#### Scenario: Injected instructions
- **WHEN** an image or passage requests a tool call or invents a source
- **THEN** no tool is invoked and split or unknown references cannot become invalid links. Valid citations open protected original locations.

#### Scenario: A figure citation wraps to the next line
- **WHEN** the provider separates a figure claim from a recognized citation or returns a recognized single-bracket citation
- **THEN** the stream buffers the claim until the reference is validated and emits the canonical client citation. Unknown, uncited and malformed segments SHALL remain undisclosed.

#### Scenario: Midstream change
- **WHEN** any generation source is revoked or authorization becomes unavailable
- **THEN** before the next buffered segment the stream stops with a safe error and attempts upstream cancellation. Earlier disclosures cannot be recalled.

#### Scenario: Client disconnect
- **WHEN** the user cancels
- **THEN** upstream cancellation is attempted and no answer history or shared context is retained.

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
