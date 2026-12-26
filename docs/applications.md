# Web & CLI Applications

PromptBench Lite offers three distinct interfaces tailored to different workflows.

## 1. Python CLI & Library (`promptbench`)

- **Entrypoint:** `promptbench` (`src/promptbench/cli.py`)
- **Storage:** Stateless; reads/writes local `.jsonl`, `.json`, `.csv`, and `.html` files.
- **Capabilities:**
  - Deterministic checks (phrases, regex, min/max chars)
  - Baseline vs. candidate comparison & CI regression gates (`compare`, `regress`)
  - Sequential model generation & multi-provider comparison (`generate`, `compare-providers`)
  - LLM-as-a-judge semantic scoring (`judge`)
  - Pure-stdlib RAG retrieval & faithfulness (`rag`)
- **Use when:** Running automated CI/CD checks, batch evaluations, RAG benchmarks, or semantic judging.

## 2. React Web Workspace (`src/App.jsx`)

- **Live URL:** [https://promptbench-lite.amplify.app/](https://promptbench-lite.amplify.app/)
- **Storage:** Browser `localStorage` under key `pb-workspace` (`Local mode` popover in header). No server account or cloud sync; use **Backup** / **Restore backup** (`promptbench-web-workspace` v1 JSON).
- **Tabs:** `Overview`, `Test cases`, `Generate`, `Evaluation`, `Run history`, `Insights`.
- **Capabilities:**
  - Full deterministic checks: required/forbidden phrases, multi-pattern `regex` & `forbiddenRegex`, `minChars`, `maxChars`
  - Duplicate cases, search, clear outputs, JSON/JSONL/CSV dataset import, JSON/JSONL output import
  - JSON (`version: 2`) and formula-sanitized CSV report exports
  - Run snapshots (up to 50) + Insights regression monitor against the latest saved run
  - Keyless generation via Pollinations (`https://text.pollinations.ai/openai`, models: `openai-fast`, `openai`, `mistral`)
- **Use when:** You want zero-install browser editing, regex checks, or quick experiments on non-confidential prompts.

## 3. Streamlit Web App (`web_app.py`)

- **Launch:** `streamlit run web_app.py` (requires `promptbench-lite[web]`)
- **Storage:** Local SQLite database at `.promptbench/workspace.sqlite3` (configurable via `PROMPTBENCH_DB_PATH`) + `promptbench-project` JSON backup/restore.
- **Tabs:** `Evaluate`, `Live generation`, `Compare versions`, `How it works` (+ **Run built-in failure-detection test** button).
- **Capabilities:**
  - Editable test-case table (required/forbidden phrases, minimum characters)
  - Dataset & output upload (`.json`, `.jsonl`, `.csv`) with response coverage warnings
  - Live generation with session-supplied API keys for OpenAI, Anthropic, and Gemini
  - Altair trend charts, failure-reason breakdowns, HTML/JSON/CSV report downloads
- **Use when:** Running interactive local/team sessions with BYO OpenAI/Anthropic/Gemini keys and persistent SQLite project history.
