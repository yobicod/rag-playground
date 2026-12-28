# P0 live verification still pending

Archiving the implementation closes the baseline reporting task. Post-fix live quality remains unverified. No paid calls are authorized. Require explicit approval for the evaluation scope and budget before running any live work.

Use the [saved baseline](results/live-summary.md) and keep new observations separate. Preserve the 30-question bilingual corpus, 22 held-out IDs, permissions, model settings and context limits. Record any differences and keep tuning examples separate.

- [ ] Recheck the six answerable table abstentions. Compare dense top 20, dense and reranked top five, MRR, cited source, numeric value, units and abstention by language. Offline recovery of evidence does not establish correct answers.
- [ ] Recheck the three figure errors and the previously successful figure. Record citation validity, answer correctness and redacted failure categories. The original traces cannot establish the raw response format.
- [ ] Run OCR on the corrected Thai scan. Compare digits and combining marks against the label. Exclude the original malformed raster from quality estimates.
- [ ] Repeat the negative cases and unauthorized-scope control. Report disclosures separately and investigate any leak before release. Save the dated results and update this checklist only with measured evidence.
