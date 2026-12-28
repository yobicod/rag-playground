# document-deletion Specification

## Purpose

Exclude deleted evidence at commit and track removal from all active local stores.

## Requirements

### Requirement: Terminal deletion
The system SHALL accept owner deletion from every non-deleted state with 202 and commit DELETED, version increment, pending cleanup, audit and durable work atomically.

#### Scenario: Store outage
- **WHEN** a deletion commits while vectors or objects are unavailable
- **THEN** new list, search, download, citation, retry and artifact access exclude it immediately even if cleanup fails.

#### Scenario: Transaction failure
- **WHEN** recording cleanup work fails during deletion
- **THEN** the transaction rolls back without reporting success.

### Requirement: Writer exclusion
The system SHALL serialize cleanup against ingestion writes and require current eligibility before every remote ingestion attempt, write and publication.

#### Scenario: Late completion
- **WHEN** deletion occurs during vision or vector upsert and an old job is replayed
- **THEN** after detection no new processing request or publication occurs. Cleanup waits for writers and reconciliation removes residual data.

### Requirement: Verified purge
The system SHALL retry and reconcile incomplete removal independently of permanent logical exclusion and retain only minimal non-content tombstone and audit metadata.

#### Scenario: Partial cleanup
- **WHEN** any affected active store cannot confirm removal
- **THEN** cleanup remains incomplete and lag is observable.

#### Scenario: Recovery
- **WHEN** stores recover
- **THEN** all generations and versions of vectors, chunks, lexical entries, extracted data, originals, artifacts and content caches are verified absent before completion. Healthy cleanup targets five minutes.
