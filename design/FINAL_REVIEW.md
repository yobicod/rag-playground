# Review report • Policy Library

## Discovery and decisions

Read PRD v2 in full. The browser showed a signed-out session at localhost:3000. Its large heading and dark header dominate a two-field task, and reviewers cannot discover seeded identities from the form. The operator-defined password was unavailable. Authenticated findings below come from reading the sole Next page and its chat component. They are design observations, not results of signed-in testing on the original app.

1. A paged list without search or status filters makes failed uploads hard to find. The [library](screenshots/library-1440.jpg) brings filters, owner and status together and moves destructive actions into a menu.
2. Details and questions share the original page. The question form submits no user-selected document scope. The new [question workspace](screenshots/answer.jpg) makes the scope editable and carries a file selection into a new question. The [reader](screenshots/viewer-1280.jpg) highlights evidence with location labels.
3. The existing detail pane offers metadata, optional image preview and download. The proposal adds source navigation for PDF, DOCX and figures. Retry excludes quarantined files as in the existing UI.
4. The PRD permits CLI account administration. People & groups is an optional visual extension. Activity covers part of P1. Neither implies private-file visibility. Both are absent from the current web route.

## Coverage

|PRD|Prototype evidence|Boundary|
|---|---|---|
|FR-01|Sign-in, sign-out, expired state, seeded identities, inactive user|No actual credentials or token checks|
|FR-02–03|File picker, acknowledgement, type/size checks, queue, status, retry, quarantine, sample download|No byte parsing, scanning, page-count enforcement or original storage. Download returns a labeled text facsimile|
|FR-04|Single-turn scope, Thai and English prompts, progressive answer, stop, abstention, outage and revocation examples, source links|Scripted keyword matching and synthetic source templates. Uploaded names do not change the underlying sample evidence|
|FR-05|User/group grants, revoke, reader restrictions, tenant separation, deletion and cleanup-pending event|Browser simulation only. No security enforcement, worker recovery or physical cleanup. Cross-tab changes can interrupt the stream conservatively|
|FR-06|All six product screens, dialogs, mobile drawer, empty/error scenarios|English interface with bilingual samples|
|P1|Filtered audit records and sample metrics|No measured performance, cost, retrieval evaluation or health checks|

## Browser evidence

[Compare 32 screenshots](review.html) · [Overview](screenshots/overview.jpg). The in-app browser captured the six product screens, gallery and design reference at 1440, 1280, 768 and 390 CSS pixels with an 880px viewport height. Full-page captures include below-fold material. Reviewed contact sheets and selected direct captures. No measured page width exceeded its viewport. A multi-frame inspection experiment rendered blank, so the evidence uses individual page captures.

- Pass 1 adjusted phone gutters, stacked file metadata, balanced the four mobile metrics and shortened the tablet reader inspector.
- Pass 2 added a phone sort menu, restored category and role context on small gallery rows, tightened account spacing and limited image-only suggestions to claims.
- Exercised seeded sign-in, shared filter, sample upload and disclosure, Pending → Processing → Ready, grant/revoke, scoped streaming, source navigation, deletion, reset and admin denial. The sample benefit matched ฿6,200 on page 2. The default gallery example uses ฿5,000. No console errors appeared in the final browser check.
- Inspected accessible names and state changes. Native controls, labeled dialogs, text status and reduced motion are present. Remaining risks include focus restoration after row replacement, announcement frequency during streaming and contrast of subtle field outlines. No full keyboard, screen reader, cross-browser or device audit. Alternate errors, retry, group editing, downloads and every filter combination were not individually exercised.

No production acceptance, security, performance or live provider tests were run. The design does not claim PRD AC01–20 passed. The production app, PRD and dependencies were left unchanged.

## Decisions for approval

Should account management stay in the CLI for the MVP? Which administrators may inspect operational events? Should evidence open alongside the question on larger displays? Confirm the final provider retention wording and configurable upload limits before implementation.
