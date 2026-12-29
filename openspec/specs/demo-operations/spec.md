# demo-operations Specification

## Purpose

Make deployment, provider dependencies and performance claims reproducible.

## Requirements

### Requirement: Local startup
The system SHALL provide one-command configured Compose startup, migrations, seeded identities in two tenants, private persistent stores and separate liveness and readiness without paid probes.

#### Scenario: Restart
- **WHEN** the stack restarts with persistent volumes
- **THEN** files, grants and indexes survive and unfinished work resumes.

#### Scenario: Clean build
- **WHEN** the demo runs on a CPU host
- **THEN** no AI runtime, GPU, weights, LangChain or LangGraph is needed.

### Requirement: Evidence and limits
The system SHALL bound work and report redacted stage timing, failures, cleanup lag, usage and estimated cost separately for mock and live tests.

#### Scenario: Capacity exercise
- **WHEN** mixed mutations run alongside a target of 2 questions per second and up to 20 concurrent querying clients
- **THEN** the report records achieved rate, concurrency, latency, errors, quota conditions and authorization outcomes without logging sensitive content.

#### Scenario: Quality exercise
- **WHEN** the labeled synthetic suite runs
- **THEN** extraction, retrieval, citations, groundedness, abstention and disclosures are reported by modality and language. Live verification requires separate budgeted evidence.

### Requirement: Restricted operational audit
The system SHALL expose only redacted tenant-local audit metadata and operational summaries to authorized tenant administrators.

#### Scenario: Tenant administrator inspects failures
- **WHEN** an administrator opens the operational view
- **THEN** the view shows tenant-local outcomes, failure counts, cleanup lag and stage timings without document content, prompts, answers or credentials.

#### Scenario: Unauthorized audit request
- **WHEN** an ordinary user requests audit data or an administrator targets a different tenant
- **THEN** the server discloses no restricted records or counts, and audit access grants no document permissions.
