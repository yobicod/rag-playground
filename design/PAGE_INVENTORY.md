# Policy Library • surface map

The existing Next app has one user route (/). Sign-in was observed live. The remaining states were mapped from app/page.tsx and chat.tsx because the seeded password is operator-defined.

|Prototype|Current equivalent and change|Access and states|
|---|---|---|
|login|Signed-out root, add explicit sample identities|Everyone, invalid, inactive, expired, waiting|
|library|Documents list, add filename search, status filter, sorting, owned/shared tabs|Both roles, paginated, empty, loading, unavailable, pending, processing, ready, failed, quarantine|
|viewer|Inline details and preview become a source reader|Owner or reader, PDF pages, DOCX sections, image, uncertainty, download, unavailable|
|ask|Inline question form becomes single-turn workspace with optional scope|Both, ready only, searching, streaming, stop, evidence, abstention, degraded, timeout, rate limit, changed access|
|people|New account and group editor, CLI allowed by §7|Administrator, activate/deactivate, create, edit membership, denied|
|activity|New P1 audit and operational summary|Administrator by assumption, filter, no matching events, cleanup|
|index / system|Review only|Gallery, scenario links, live style reference|

Library overlays include row actions, upload with acknowledgement and validation, manage read grants by person or group, revoke, retry and confirm permanent removal. Reader reuses owner actions. Navigation includes mobile drawer and account menu. Dialogs use library deep links for independent review. There is no public link, trash recovery, signup, persistent conversation or cross-tenant directory. Evaluation, deployment and model configuration are operator work outside the web UI.
