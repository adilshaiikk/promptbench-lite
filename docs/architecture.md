# Architecture

PromptBench Lite is structured around a zero-dependency Python evaluation core with three presentation/integration layers.

## System Overview

```text
+---------------------------+   +-----------------------------+   +-------------------------+
|   React Web Workspace     |   |     Streamlit Web App       |   |   Python CLI & Library  |
|   (src/App.jsx, Vite)     |   |     (web_app.py)            |   |   (promptbench.cli)     |
| - Browser localStorage    |   | - SQLite (workspace.py)     |   | - Local files           |
| - Keyless Pollinations    |   | - Session BYO API keys      |   | - Env var API keys      |
+-------------+-------------+   +--------------+--------------+   +------------+------------+
              |                                |                               |
              v                                v                               v
      src/evalUtils.js                 promptbench.core                promptbench.{core,
      (JS deterministic                promptbench.web_import          providers, rag,
       checks & importers)             promptbench.web_reports         regression, semantic}
                                       promptbench.providers
```

## Module Breakdown (`src/promptbench/`)

- `core.py`: `TestCase`, `EvaluationResult`, `ComparisonResult`, `load_cases`, `load_outputs`, `evaluate`, `evaluate_all`, `compare_results`, `summarize`, `write_csv_report`, `write_html_report`, `sanitize_csv_cell`.
- `providers.py`: Stdlib `urllib.request` adapters for OpenAI, Anthropic, and Gemini with bounded retries, `Retry-After` support, `2 MiB` response cap, and `compare_providers`.
- `regression.py`: `RegressionThresholds`, `RegressionReport`, `evaluate_regression`, `load_results_from_report`.
- `semantic.py`: `evaluate_semantically`, `load_references`, `summarize_semantic`.
- `rag.py`: `chunk_text`, `TfidfRetriever`, `precision_at_k`, `recall_at_k`, `reciprocal_rank`, `mean_reciprocal_rank`, `faithfulness_score`, `evaluate_rag`.
- `workspace.py`: `WorkspaceStore` SQLite schema (`workspaces`, `test_cases`, `evaluation_runs`) and `promptbench-project` v1 backup/restore.
- `web_import.py`: CSV/JSON/JSONL upload parsers (`parse_case_upload`, `parse_output_upload`) and response coverage checks.
- `web_reports.py` & `web_analytics.py`: Standalone HTML report rendering and Altair chart/failure-reason helpers for Streamlit.
- `cli.py`: `argparse` entrypoint wiring all 7 subcommands.

## Security & Privacy Boundaries

- **API Keys:** CLI/API adapters read keys from environment variables (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`); Streamlit accepts keys in session state only. Keys are never written to reports or SQLite.
- **CSV Formula Sanitization:** `sanitize_csv_cell` (Python) and `sanitizeCsvCell` (JS) prefix leading `=`, `+`, `-`, `@`, `\t`, `\r` with `'` before writing CSV cells.
- **HTML Escaping:** `write_html_report` escapes all case IDs, failure messages, and outputs with `html.escape`.
- **Optional FastAPI (`api/main.py`):** Enforces constant-time bearer token auth (`hmac.compare_digest`), strict Pydantic schemas (`extra="forbid"`), per-IP/token rate limiting, concurrency semaphore, and `PROMPTBENCH_TRUSTED_PROXIES` allowlisting for `X-Forwarded-For`.
