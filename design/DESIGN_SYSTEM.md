# Policy Library design system

Use styles/tokens.css as the scale and pages/system.html for rendered samples. White work surfaces sit beside a cool gray navigation rail. Blue identifies selection and primary actions. Green, amber and red always accompany text. Use a single hairline between records. Reserve elevation for the reader sheet, active segment, review preview and modal.

System UI with optical sizing, 400 body, 500 controls, 600 labels, 700 titles. Use 13px metadata, 15px body, 20px section titles and 32px page titles. Space on a four-point scale. Controls use 9px corners, sheets 16px. Outline pictograms use a 24-unit grid with rounded strokes. File types use folded paper silhouettes with explicit extensions.

Desktop uses a 236px rail and centered flexible workspace. At 950px navigation moves to a drawer. Below 680px rows stack metadata under the filename, forms expand, and the reader inspector follows the source. Keep primary controls reachable at 40–44px. Tables use labeled columns and numeric alignment. Metrics pair numbers with units.

Use native dialog focus containment and Escape, explicit input labels, visible keyboard focus and live feedback. Destructive actions name the file and explain consequences. Show recoverable errors beside the task. Use a short fade on modal entry and disable motion with reduced motion. Never rely on an animation to communicate progress.

## Token reference

|CSS name|Value|Use|
|---|---|---|
|--ink / --muted|#191c22 / #606875|Titles and secondary text|
|--paper / --wash / --line|white / #f5f6f9 / #e2e5eb|Surface hierarchy|
|--blue / --tint|#0666d7 / #e4efff|Actions and selection|
|--green / --amber / --red|#137856 / #925300 / #bf3434|Ready, in progress, blocked|
|--s / --gap|4 / 16 px|Spacing foundation|
|--r / --sheet|9 / 16 px|Controls and panels|
|--speed|160 ms|Transitions|
|--rail|236 px|Desktop navigation|

The system page renders the actual CSS variables. Dense lists align by column on desktop. Mobile has a sort menu, two-column service metrics and paired viewer actions. A direct file citation includes a section, page or figure. Use the same source label in the reader.
