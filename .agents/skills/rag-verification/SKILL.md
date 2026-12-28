---
name: rag-verification
description: Review rag-playground P0 handoff evidence, run offline RAG regressions, or investigate retrieval, citation and OCR failures. Skip for unrelated development.
---

# Verify the RAG application

Resolve paths from the repository root. Read only the evidence needed for the request.

- For implementation history, use the task list, design and verification record in `openspec/changes/archive/2026-12-29-add-permission-aware-multimodal-rag/`. Compare current behavior with `openspec/specs/`. Separate archived results from fresh runs.
- For startup, recovery, browser checks or mixed load, follow `README.md`. Use disposable stores, a blank OpenRouter key, zero configured budgets and mocked inference. Keep the running demo isolated. Never run paid probes under the current authorization.
- For table and figure regressions, run `uv run pytest -q tests/test_chat_evidence.py` and `uv run python -m evaluations.structural`. Use `tests/compose_rag.py` in the isolated API container to exercise authorized table recovery, revocation before reranking, wrapped citations and deletion with real stores.
- For baseline metrics, read `evaluations/results/live-summary.md`. Rescore saved observations locally with the commands below. Compare source recall separately from correct cited answers.

```sh
for ranking in dense ranked_sources; do
  uv run python -m evaluations.report fixtures/labels.jsonl evaluations/results/live-observations.jsonl --split held_out --ranking "$ranking"
done
```

The baseline predates the fixes. Offline table recovery establishes evidence availability. Mock figure tests establish citation handling. Neither establishes live answer quality. The original figure traces lack raw failed responses. Use `evaluations/pending-live.md` for unresolved table, figure and corrected Thai OCR checks. Keep them pending until separately authorized live evidence exists.
