# Live OpenRouter verification

The synthetic smoke passed embeddings, rerank, vision and streamed generation. Embeddings returned 1,536 values and the upstream identifier `text-embedding-3-small`. The adapter accepts that exact alias for its configured OpenAI model. The smoke checks reported about $0.0066 in provider usage.

The evaluation ran before the smoke-only budget reply arrived. The original and resumed corpus runs and scan probes reported about $0.2718 in additional usage. Total reported usage across this work was about $0.2784. The disposable Compose stacks used the key’s existing $2 ceiling and were stopped. The workspace `.env` was unchanged.

## Held-out retrieval

The original corpus has 30 questions. The held-out split has 22 questions, including 18 answerable and four negative cases. A separate unauthorized-scope control abstained. The evaluation observed zero unauthorized disclosures.

| Ranking | Held-out source recall | MRR at cutoff |
|---|---:|---:|
| Dense top five | 8/18 | 0.444 |
| Dense top 20 | 15/18 | 0.476 |
| Reranked top five | 14/18 | 0.696 |

Reranked top-five recall was 6/9 for English and 8/9 for Thai. Each gold label identifies a document and evidence modality. Rankings are sliced before checking whether the gold source appeared.

All eight held-out text answers and one figure answer matched their expected content and cited the labeled evidence. Six answerable table cases abstained and three figure cases returned answer errors. All four negative cases abstained. Table cells themselves were extracted correctly on all ten DOCX fixtures. The English scan matched after normalization. The original Thai scan failed to render digits and some combining marks, so its OCR output is excluded as invalid fixture evidence. The corrected raster and PDF were inspected locally and still need live OCR verification.

Raw synthetic evidence is available in [the observations](live-observations.jsonl) and [the extraction records](live-extraction.jsonl). P0 evaluation remains open for the corrected Thai OCR rerun and follow-up on the table abstentions and figure response errors.
