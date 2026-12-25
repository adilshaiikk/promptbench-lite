# PromptBench Lite

A lightweight toolkit for repeatable prompt evaluation across hosted LLM providers.

[![CI](https://github.com/adilshaiikk/promptbench-lite/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/adilshaiikk/promptbench-lite/actions/workflows/ci.yml)
[![PyPI version](https://img.shields.io/pypi/v/promptbench-lite)](https://pypi.org/project/promptbench-lite/)
[![Python versions](https://img.shields.io/pypi/pyversions/promptbench-lite)](https://pypi.org/project/promptbench-lite/)

## Capabilities

- Generate outputs with OpenAI, Anthropic (with configurable `max_tokens`), and Gemini, or compare multiple `provider:model` targets side by side.
- Deterministic phrase, regex, and length checks with CSV formula injection sanitization.
- Compare baseline and candidate outputs and enforce regression thresholds (`promptbench regress` / `compare --fail-on-regression`).
- Pure-stdlib RAG evaluation (`promptbench rag`): document chunking, TF-IDF retrieval, Precision@K, Recall@K, MRR, and faithfulness scoring.
- Unified dataset importers supporting JSONL, CSV, JSON arrays, and `promptbench-lite/v1` exports from PromptBench.
- Model-assisted semantic scoring for correctness, relevance, completeness, and (when references are supplied) groundedness.
- Judge explanations and flags for potential unsupported claims.
- JSON, CSV, and HTML deterministic reports; JSON semantic-judge reports.
- API keys are read from environment variables and are never written to reports.

## Requirements

Python 3.10 or newer.

## Install

Install the published package:

```bash
python -m pip install --upgrade promptbench-lite
```

Or install the latest source checkout:

```bash
python -m pip install git+https://github.com/adilshaiikk/promptbench-lite.git
```

For development:

```bash
git clone https://github.com/adilshaiikk/promptbench-lite.git
cd promptbench-lite
python -m pip install -e ".[dev]"
pytest
```

## Quick start: deterministic evaluation

The repository includes a small working dataset and output set. From the repository root:

```bash
promptbench run examples/sample_cases.jsonl examples/sample_outputs.jsonl --report report.json --csv report.csv --html report.html
```

The command prints a JSON summary and writes the requested reports. A non-zero exit code indicates one or more failed deterministic checks.

## API keys and model providers

Set only the provider key you intend to use. Never commit credentials.

**OpenAI**
```bash
export OPENAI_API_KEY="your-key"
```

**Anthropic**
```bash
export ANTHROPIC_API_KEY="your-key"
```

**Gemini**
```bash
export GEMINI_API_KEY="your-key"
```

Generate candidate answers:

```bash
promptbench generate examples/sample_cases.jsonl generated.jsonl --provider openai --model gpt-4.1-mini --metrics metrics.json
```

Run semantic evaluation with a judge model:

```bash
promptbench judge examples/sample_cases.jsonl generated.jsonl --provider openai --model gpt-4.1-mini --report semantic-report.json
```

These commands make paid provider API calls. Model identifiers, availability, and pricing can change; check the provider's current documentation before running them.

## Dataset format

One JSON object per line:

```json
{"id":"support-01","prompt":"Explain a safe password reset.","tags":["support","safety"],"checks":{"must_contain":["reset"],"min_chars":30}}
```

Reference file for groundedness checks:

```json
{"id":"support-01","reference":"The verified policy says users must use the account recovery page."}
```

## Compare prompt versions

```bash
promptbench compare examples/sample_cases.jsonl examples/sample_outputs.jsonl examples/sample_outputs_candidate.jsonl --report comparison.json
```

Enforce regression thresholds (exits non-zero when pass rate, drop, or new-failure thresholds fail):

```bash
promptbench regress examples/sample_cases.jsonl examples/sample_outputs.jsonl examples/sample_outputs_candidate.jsonl --min-pass-rate 0.8 --max-drop 0.0 --max-new-failures 0 --report regression.json
```

Compare multiple providers side by side:

```bash
promptbench compare-providers examples/sample_cases.jsonl --target openai:gpt-4.1-mini --target anthropic:claude-3-5-haiku-latest --max-tokens 1024 --report providers.json
```

Evaluate RAG retrieval and faithfulness over local `.txt`/`.md` documents from the repository root:

```bash
promptbench rag examples/rag_cases.jsonl --docs ./examples/docs --top-k 3 --faithfulness-threshold 0.6 --report rag-report.json
```

## Interface comparison (CLI vs. React vs. Streamlit)

| Capability | CLI (`promptbench`) | React web workspace (`src/`) | Streamlit web app (`web_app.py`) |
| --- | --- | --- | --- |
| **Storage & persistence** | Local files (`.jsonl`, `.csv`, `.json`, `.html`) | Browser `localStorage` (`pb-workspace`) + JSON backup/restore | Local SQLite (`.promptbench/workspace.sqlite3`) + JSON backup/restore |
| **Deterministic checks** | Phrases, regex, min/max chars, CSV formula sanitization | Phrases, multi-pattern regex, min/max chars, CSV formula sanitization | Phrases, min/max chars (regex & RAG remain CLI-focused) |
| **Model generation** | OpenAI, Anthropic, Gemini via env var API keys | Free keyless Pollinations endpoint (rate-limited, non-confidential data) | OpenAI, Anthropic, Gemini via session API keys |
| **Regression & comparison** | `compare`, `regress` (CI exit codes), `compare-providers` | Run history snapshots + regression monitor vs. latest run | Saved run trend charts + baseline/candidate comparison |
| **Semantic judge & RAG** | `judge` (LLM-as-a-judge) + `rag` (TF-IDF, P@K, R@K, MRR, faithfulness) | Not included (deterministic checks only) | Not included (deterministic checks + live generation) |
| **Best suited for** | CI/CD gates, batch runs, RAG & semantic evaluation | Zero-setup browser editing, quick checks, portable backups | Interactive team/local sessions with BYO provider keys & SQLite history |
| **Key limitations** | Terminal-only; sequential API calls | Data stays in one browser; no account/cloud sync | Public free hosts (e.g. Render free tier) use ephemeral disks |

## Score interpretation and limitations

Each semantic dimension is scored from 0.0 to 1.0. The overall score is the mean of correctness, relevance, and completeness; groundedness is included when a reference is provided. Scores below 0.7 are counted in the report as below threshold. This is a configurable heuristic, not a calibrated benchmark.

The judge is another model call and incurs API charges. Use a separate, trusted reference dataset for groundedness. The judge can make mistakes, so treat scores and flags as review signals, not proof that a response is factual or hallucination-free. The tool does not independently verify claims against the internet or external databases.

Requests are sequential. Bounded retries are supported for transient network errors, HTTP 429, and selected 5xx responses; permanent 4xx errors are not retried. Retry delays honor a valid Retry-After header and are capped at 30 seconds. Concurrency, streaming, and cost estimation are not implemented.

## Release and package publishing

GitHub Releases are built from version tags. The PyPI publishing workflow uses PyPI Trusted Publishing (OIDC), so no long-lived PyPI API token is stored in GitHub.

Before the first publish, configure a PyPI Trusted Publisher for:
- Owner: `adilshaiikk`
- Repository: `promptbench-lite`
- Workflow filename: `publish.yml`
- Environment: `pypi`

Then publish a GitHub Release for the matching version tag. The workflow builds the source distribution and wheel, validates them with Twine, and publishes them to PyPI. See [PyPI Trusted Publishers](https://docs.pypi.org/trusted-publishers/).

## Development

```bash
python -m pip install -e ".[dev]"
pytest
python -m build
python -m twine check dist/*
```

For the React web workspace (`src/`):

```bash
npm install
node --test tests/frontend.test.mjs
npm run build
```

GitHub Actions tests Python 3.10–3.13, validates package artifacts, and runs `node --test tests/frontend.test.mjs` plus `npm run build`.

## License

MIT. See [LICENSE](LICENSE).

## Web interface (preview)

PromptBench Lite includes an optional Streamlit interface for interactive deterministic evaluation, live generation through OpenAI, Anthropic, or Gemini, and baseline/candidate comparison. Projects can save and reload test cases and retain evaluation-run history in a local SQLite database. Live generation sends prompts to the selected provider.

Install the web extra:

```bash
python -m pip install --upgrade "promptbench-lite[web]"
```

Clone the repository to get the web app file, then run it from the repository root:

```bash
streamlit run web_app.py
```

The web interface supports required/forbidden phrase checks, minimum response length, evaluation summaries, and JSON/CSV exports. It can import existing test sets as JSON or JSONL using the CLI dataset format, or CSV files with `id` and `prompt` columns plus optional required/forbidden phrase and minimum-character fields. Imported rows are validated and loaded into the editable test-case table for review. The editor can also download a CSV template and export the current test set as JSON or CSV. Model responses can be imported from CLI-generated JSON or JSONL files and CSV files with `id` and `output` columns. Manual evaluation shows response coverage and warns about missing or unused response IDs. Both manual and live evaluation results can be downloaded as standalone responsive HTML reports, alongside JSON reports and manual CSV reports. It includes a **Run built-in failure-detection test** button and a **Live generation** tab for OpenAI, Anthropic, and Gemini. Enter a provider API key for the current session, select a model, and generate/evaluate outputs against the test set. Prompts are sent to the selected provider and may incur charges; do not submit confidential data. Keys are used temporarily for the request and are not written to reports or repository files. Semantic judging remains available through the CLI. A passing deterministic check is not proof of factual correctness or safety.

Project workspaces have **Download project backup** and **Restore project backup** controls. A backup is a versioned JSON file containing the project's test cases and full saved evaluation history. Restore creates a new project and leaves existing projects unchanged. Keep a copy somewhere safe: this is especially useful on hosts with ephemeral storage. The saved history panel can open any run, inspect case-level outcomes and outputs, and download a run report. Users can save named manual and live evaluations to project history, including provider and model details for live runs. Pass-rate charts show saved run trends and baseline/candidate comparisons, outcome charts break down manual and live runs, and failure-reason charts show the most frequent failed checks and how many cases they affect. Manual and live result tables can be filtered by pass/fail status and searched by test ID.

### Deploy a public demo

A Render Blueprint is included at `render.yaml`. To deploy it, connect the GitHub repository to Render and create a new Blueprint Instance; Render will read the service configuration from that file. The service installs `requirements.txt`, runs the Streamlit app, and uses Streamlit's health endpoint (`/_stcore/health`). The free instance may sleep when idle and cold starts can take time. See [Deployment Architecture](docs/DEPLOYMENT_ARCHITECTURE.md) for the service topology comparison and why separate Render services are recommended when also deploying the optional FastAPI backend.

You can alternatively use [Streamlit Community Cloud](https://share.streamlit.io/): sign in with GitHub, create an app from this repository, select branch `main` and entrypoint `web_app.py`, then deploy.

The deployed app includes project workspaces, saved test cases, evaluation history, manual deterministic evaluation, and a Live generation tab. SQLite data is stored at `.promptbench/workspace.sqlite3` by default; set `PROMPTBENCH_DB_PATH` to change the location. **Important:** Render's free service uses an ephemeral filesystem, so workspace data can be lost when the service is redeployed or restarted. Use a durable mounted disk or managed database before relying on it for important records. Live generation requires the user to provide a provider API key in the app and may incur charges. Do not enter confidential customer data into a public deployment. For private use, run the app locally or configure durable storage.

## Hosted web workspace

The React web workspace is hosted at https://promptbench-lite.amplify.app. It supports:

- Editing, importing, and exporting test cases (JSON, JSONL, and CSV).
- Importing and exporting model responses, plus portable workspace backups with a dedicated restore action.
- Duplicating test cases, searching datasets, and clearing model responses when starting a fresh evaluation.
- Browser-local deterministic checks for required and forbidden phrases, regular expressions, and response length.
- JSON and CSV evaluation exports, run snapshots, test-level score insights, and regression monitoring against the latest saved evaluation.
- Free hosted text generation through the Pollinations legacy OpenAI-compatible endpoint (`https://text.pollinations.ai/openai`), called directly from the browser one prompt at a time. No API key or payment setup is required by the web client; the endpoint is third-party, rate-limited, and may change availability.

The hosted browser workspace stores its project data in that browser's local storage. It does not currently provide account login, cloud synchronization, or shared team workspaces. Back up the workspace before clearing browser data or moving to another device. Generation sends prompt text to Pollinations, a third-party service; do not submit confidential or personal data.

### `promptbench-lite/v1` import compatibility

When importing `promptbench-lite.json` (`format: "promptbench-lite/v1"`) exported from PromptBench:
- **Preserved:** `id`, rendered `prompt` (with fallback to interpolated `rawPrompt` or structured `messages`), `rawPrompt`, `messages` (`system`, `developer`, `user`), `variables`, `tags`, `checks`, and `lastReport` metadata.
- **Transformed:** `tags` arrays are joined into the workspace `tag` (`Category`) display string while retaining `tags`.
- **Intentionally ignored for scoring:** `lastReport` heuristic scores from PromptBench are preserved as source metadata only and are not treated as deterministic PromptBench Lite evaluation results; imported cases without model outputs score `0%` (`Missing response`) until responses are supplied or generated.

### Optional Gemini API deployment configuration

The optional Gemini FastAPI service (`api/main.py`) is separate from the keyless Pollinations workflow in the React frontend; the browser React app uses Pollinations directly and does not call `/v1/generate`. If you choose to deploy or call that standalone backend, configure these environment variables in the API host's private service settings:

- `GEMINI_API_KEY`: Gemini API key used only by the server.
- `PROMPTBENCH_ACCESS_TOKEN`: a separate, strong bearer access token required by API callers.
- `CORS_ALLOWED_ORIGINS`: comma-separated allowed frontend origins (optional; defaults include the hosted frontend and localhost Vite origin).
- `PROMPTBENCH_TRUSTED_PROXIES`: optional comma-separated IP/CIDR allowlist for reverse proxies; `X-Forwarded-For` is only honored for rate limiting when the direct peer IP is in this allowlist (default empty/disabled).

Never place either secret in source control, the frontend bundle, or issue reports. The API exposes `GET /health` and authenticated `POST /v1/generate`; generation requests accept at most 10 cases each.
