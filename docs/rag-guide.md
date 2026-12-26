# RAG Evaluation Guide

`promptbench.rag` provides a zero-dependency, pure-stdlib Retrieval-Augmented Generation (RAG) evaluation pipeline covering document ingestion, word-based chunking, TF-IDF retrieval, ranking metrics, and token-overlap faithfulness.

## Pipeline Overview

1. **Ingestion & Chunking (`chunk_text`, `TfidfRetriever.add_documents`):**
   - Reads `.txt` and `.md` files (UTF-8) from a directory (`--docs`).
   - Splits text on whitespace into overlapping word chunks (`chunk_size=60`, `overlap=15` by default).
   - Assigns deterministic IDs: `<filename>#chunk-<index>` (e.g., `refund_policy.md#chunk-0`).
2. **Indexing & Retrieval (`TfidfRetriever`):**
   - Tokenizes lowercase alphanumeric terms (`[a-z0-9]+`), filtering common English stopwords (falling back to all tokens if every token is a stopword).
   - Computes smoothed IDF (`log((N + 1) / (df + 1)) + 1.0`) and TF-IDF cosine similarity.
   - `retrieve(query, top_k=3)` returns the top-k `(DocumentChunk, score)` pairs with `score > 0.0`.
3. **Metrics (`evaluate_rag_case`, `summarize_rag`):**
   - **Precision@K (`precision_at_k`):** Fraction of top-k unique retrieved chunk IDs present in `relevant_chunk_ids` (falls back to `retrieval_precision` over `expected_keywords` if `relevant_chunk_ids` is empty).
   - **Recall@K (`recall_at_k`):** Fraction of `relevant_chunk_ids` found in top-k retrieved IDs (falls back to `context_recall` over `expected_facts` if `relevant_chunk_ids` is empty).
   - **MRR (`reciprocal_rank` / `mean_reciprocal_rank`):** `1 / rank` of the first relevant chunk.
   - **Keyword Precision (`retrieval_precision`):** Fraction of retrieved chunks containing at least one `expected_keywords` substring.
   - **Context Recall (`context_recall`):** Fraction of `expected_facts` with >= 50% content-token overlap in the combined retrieved context.
   - **Faithfulness (`faithfulness_score`, aliased as `groundedness_score`):** Fraction of answer content tokens present in the combined retrieved chunks. `is_faithful` is `True` when `faithfulness >= faithfulness_threshold` (default `0.6`).

## Input Format (`examples/rag_cases.jsonl`)

Each line is a JSON object with `id`, `question` (or `prompt`), and optional `relevant_chunk_ids`, `expected_keywords`, `expected_facts`, and `answer`:

```json
{"id":"rag-refund-01","question":"How long do full refunds take to process?","relevant_chunk_ids":["refund_policy.md#chunk-0"],"expected_keywords":["refunds","30 days"],"expected_facts":["Full refunds are processed within 30 days"]}
```

## Tested CLI Command

Run against the included sample documents (`examples/docs/password_reset.txt`, `refund_policy.md`, `support_hours.txt`):

```bash
promptbench rag examples/rag_cases.jsonl --docs ./examples/docs --top-k 3 --faithfulness-threshold 0.6 --report rag-report.json
```

When `--answers` is omitted and cases have no `answer` field, `evaluate_rag` uses `default_extractive_generator` (returns the top retrieved chunk text). To evaluate your own generated answers, pass `--answers answers.jsonl` (`{"id": ..., "output": ...}`).

## Python API Example

```python
from promptbench import TfidfRetriever, evaluate_rag, load_rag_cases, summarize_rag

cases = load_rag_cases("examples/rag_cases.jsonl")
retriever = TfidfRetriever()
indexed = retriever.add_documents("examples/docs", chunk_size=60, overlap=15)
results = evaluate_rag(cases, retriever, top_k=3, faithfulness_threshold=0.6)
print("Indexed chunks:", indexed)
print("Summary:", summarize_rag(results))
```

## Limitations

- **Lexical matching only:** TF-IDF and token-overlap faithfulness do not capture synonyms, paraphrases, or semantic entailment.
- **File types:** `add_documents()` indexes `.txt` and `.md` files only (non-recursive).
- **Word-count chunking:** Splits on whitespace rather than Markdown headings or sentence boundaries.
