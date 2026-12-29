## ADDED Requirements

### Requirement: Restricted operational audit
The system SHALL expose only redacted tenant-local audit metadata and operational summaries to authorized tenant administrators.

#### Scenario: Tenant administrator inspects failures
- **WHEN** an administrator opens the operational view
- **THEN** the view shows tenant-local outcomes, failure counts, cleanup lag and stage timings without document content, prompts, answers or credentials.

#### Scenario: Unauthorized audit request
- **WHEN** an ordinary user requests audit data or an administrator targets a different tenant
- **THEN** the server discloses no restricted records or counts, and audit access grants no document permissions.
