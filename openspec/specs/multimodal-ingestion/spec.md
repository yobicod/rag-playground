# multimodal-ingestion Specification

## Purpose

Recover from interrupted processing while retaining accurate sources across modalities.

## Requirements

### Requirement: Recoverable processing
The system SHALL durably associate private originals with versioned work, limit retries and allow only current eligible processing to publish once.

#### Scenario: Lost work
- **WHEN** the broker resets or a worker crashes after upsert
- **THEN** reconciliation resumes unresolved work with stable identities and no duplicated published chunks. Orphan uploads are reclaimed.

#### Scenario: Required step fails
- **WHEN** required extraction or acknowledged indexing remains incomplete after retries
- **THEN** the document is FAILED with a safe code and no searchable fragments. Owner retry starts a new pending version and retires stale derivatives.

#### Scenario: Publication
- **WHEN** all required extractions, canonical chunks and vector acknowledgements match the current processing version
- **THEN** only that version becomes READY.

### Requirement: Structural evidence
The system SHALL preserve canonical text, tables and image descriptions with source location, method, model where applicable, uncertainty and structured table data.

#### Scenario: Mixed PDF
- **WHEN** a page combines native text, a table and an embedded diagram
- **THEN** ordinary text and clear tables use deterministic extraction. Ambiguous tables and diagrams receive remote interpretation. Chunks retain page and known bounds without overlapping OCR duplicates.

#### Scenario: Scans and images
- **WHEN** Thai or English scans, PNG or JPEG images require OCR
- **THEN** bounded renders or oriented crops are transcribed remotely. Unclear fields remain flagged and missing required elements cannot pass silently.

#### Scenario: DOCX order
- **WHEN** a document interleaves headings, long tables and pictures
- **THEN** sections and elements retain order, tables split by rows with headers and units, images retain references and no fictitious page or external fetch is introduced.
