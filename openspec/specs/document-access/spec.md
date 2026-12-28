# document-access Specification

## Purpose

Protect private documents and every means of discovering or sharing them.

## Requirements

### Requirement: Authenticated sessions
The system SHALL support local login, logout and current identity, rate-limit login and queries and verify signed short-lived tokens, issuer, audience, expiry and active account.

#### Scenario: Invalid identity
- **WHEN** a token is altered, expired, logged out or belongs to a disabled account
- **THEN** the request fails before document access or inference.

#### Scenario: Request abuse
- **WHEN** a caller exceeds configured limits
- **THEN** further attempts are throttled without provider calls.

### Requirement: Document authority
The system SHALL derive tenant and current memberships server-side, deny by default and restrict reading to owners and same-tenant user or group grantees. Only owners SHALL manage grants, retries and deletion.

#### Scenario: Direct access
- **WHEN** an ungranted admin or another tenant requests metadata, a download, citation, permission list or an artifact by ID
- **THEN** the API returns 404 and omits the document from lists and counts.

#### Scenario: Sharing
- **WHEN** an owner grants group read access and a member opens the document
- **THEN** the member can read it but cannot reshare, delete or retry it. Removing the last qualifying grant or membership blocks the next read without reindexing.

#### Scenario: Principal isolation
- **WHEN** an owner lists targets or submits a foreign principal
- **THEN** only same-tenant targets appear and foreign grants fail.

### Requirement: Private library
The system SHALL provide responsive keyboard-accessible login, paginated library, upload, owner actions, sharing, viewer and API-streamed downloads with safe empty, error and processing states.

#### Scenario: Upload boundary
- **WHEN** a user omits external processing acknowledgement or submits unsupported, malformed or over-limit content
- **THEN** the upload is refused before inference or fails safely if detected during isolated parsing. Suspicious files remain quarantined.

#### Scenario: Accepted upload
- **WHEN** a user acknowledges the OpenRouter disclosure and submits a valid supported synthetic file
- **THEN** the API returns 202 with ID and PENDING status. The library shows owner, status and applicable actions without public storage links.
