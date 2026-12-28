# rag-playground

- Whenever anything is added, changed, or removed, update the relevant documentation in the project-root [docs/](docs/) directory in the same change. Keep the index, system architecture, and affected draw.io sequence diagrams in sync, including the combined sequence file. Verify the updates before finishing.

- Follow [PRD.md v2.0](PRD.md) and use [DESIGN.md](DESIGN.md) for UI work. Keep changes small and use OpenSpec for spec-driven development.
- P0 is archived. [P1](openspec/changes/add-hybrid-retrieval-and-audit/proposal.md) awaits separate approval.
- Preserve tenant isolation, document authorization through retrieval and streaming, multimodal provenance and deletion consistency.
- Route all AI inference through the server-side OpenRouter adapter. No local models, LangChain or LangGraph.
- No paid calls are authorized. Use mocks, an unset provider key and zero budgets for local tests. Keep secrets out of logs and Git.
- Use [$rag-verification](.agents/skills/rag-verification/SKILL.md) for P0 history, regression checks and pending live evaluation.
