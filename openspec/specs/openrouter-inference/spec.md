# openrouter-inference Specification

## Purpose

Keep every learned operation behind one controlled server-side boundary.

## Requirements

### Requirement: Exclusive inference path
The system SHALL use only authenticated server-side OpenRouter over TLS for every inference, with no local models, direct providers, browser credentials or runtime weight downloads.

#### Scenario: Unavailable configuration
- **WHEN** credentials are absent or mandatory routing or retention policy cannot be enforced
- **THEN** live operation fails closed with an actionable setup warning. Only explicit tests can use mocks.

#### Scenario: Throttling
- **WHEN** a transient failure or 429 occurs
- **THEN** bounded retries respect Retry-After, deadline, fresh authorization and budget. Permanent errors or exhausted budgets stop safely.

### Requirement: Embedding integrity
The system SHALL validate float vectors by input index, count, finiteness, model, dimension and active generation for both documents and queries.

#### Scenario: Shuffled batch
- **WHEN** valid vectors arrive out of order
- **THEN** each vector maps to its original input.

#### Scenario: Incompatible vectors
- **WHEN** results contain repeated indices, missing data or nonfinite values
- **THEN** the batch fails without publication.

#### Scenario: Index change
- **WHEN** model or dimensions disagree with the serving collection
- **THEN** readiness fails for the mismatch and switching requires a verified fully rebuilt generation even for equal dimensions.

### Requirement: Operation contracts
The system SHALL use Responses image inputs for vision, Embeddings for vectors, Rerank for authorized strings and streamed Chat Completions for generation.

#### Scenario: Vision validation
- **WHEN** a crop needs interpretation
- **THEN** only necessary inline image data and instructions are sent. Structured text, tables, descriptions and uncertainty are validated before use.

#### Scenario: Rerank mapping
- **WHEN** results include invalid indices or replacement document text
- **THEN** invalid mappings are rejected and provider text never substitutes for authorized canonical content.

#### Scenario: Streaming protocol
- **WHEN** usage, reasoning or error frames arrive
- **THEN** only answer content can become answer text. Partial output is never automatically retried.
