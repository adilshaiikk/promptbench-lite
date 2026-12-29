# PromptBench Lite

A lightweight, repeatable prompt evaluation toolkit for testing LLM outputs across deterministic rules, regression gates, pure-stdlib RAG retrieval/faithfulness, and hosted provider APIs.

[![CI](https://github.com/adilshaiikk/promptbench-lite/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/adilshaiikk/promptbench-lite/actions/workflows/ci.yml)
[![PyPI version](https://img.shields.io/pypi/v/promptbench-lite)](https://pypi.org/project/promptbench-lite/)
[![Python versions](https://img.shields.io/pypi/pyversions/promptbench-lite)](https://pypi.org/project/promptbench-lite/)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

- **Live React Workspace:** [https://promptbench-lite.amplify.app/](https://promptbench-lite.amplify.app/)
- **PyPI Package:** [https://pypi.org/project/promptbench-lite/](https://pypi.org/project/promptbench-lite/)
- **Documentation Index:** [docs/README.md](docs/README.md)

![PromptBench Lite React workspace overview](docs/images/overview.png)

## Who It Is For

- **Prompt & AI engineers** who want fast, reproducible pass/fail checks on prompt changes before shipping.
- **CI/CD pipelines** that need deterministic regression gates (`promptbench regress` / `compare --fail-on-regression`) with zero external dependencies.
- **Teams comparing models or RAG pipelines** side by side across OpenAI, Anthropic, and Gemini, or evaluating local `.txt`/`.md` retrieval and faithfulness.

## Architecture & Interfaces

PromptBench Lite provides three interfaces over a shared evaluation core:

| Interface | Entrypoint | Storage | Model Generation | Best Suited For |
| --- | --- | --- | --- | --- |
| **Python CLI & Library** | `promptbench` (`src/promptbench/cli.py`) | Local files (`.jsonl`, `.json`, `.csv`, `.html`) | OpenAI, Anthropic, Gemini via env vars | CI/CD gates, batch runs, `judge`, `rag`, Python automation |
| **React Web Workspace** | `src/App.jsx` ([live app](https://promptbench-lite.amplify.app/)) | Browser `localStorage` (`pb-workspace`) + JSON backup | Free keyless Pollinations endpoint (non-confidential data) | Zero-setup browser editing, quick checks, portable backups |
| **Streamlit Web App** | `web_app.py` | Local SQLite (`.promptbench/workspace.sqlite3`) + JSON backup | OpenAI, Anthropic, Gemini via session API keys | Interactive local/team sessions with SQLite history |

![PromptBench Lite evaluation view](docs/images/evaluation.png)

## Quick Start

### 1. Install (Python >= 3.10)

```bash
python -m pip install --upgrade promptbench-lite
```

For optional extras (`[dev]`, `[web]`, `[api]`), see [docs/installation.md](docs/installation.md).

### 2. Run Deterministic Evaluation (CLI)

From the repository root, evaluate the included sample dataset and outputs:

```bash
promptbench run examples/sample_cases.jsonl examples/sample_outputs.jsonl --report report.json --csv report.csv --html report.html
```

A `0` exit code means all deterministic checks passed; `1` means one or more cases failed; `2` indicates invalid input, provider, or I/O errors.

### 3. Compare Baseline vs. Candidate & Enforce Regressions

```bash
promptbench compare examples/sample_cases.jsonl examples/sample_outputs.jsonl examples/sample_outputs_candidate.jsonl --report comparison.json
promptbench regress examples/sample_cases.jsonl examples/sample_outputs.jsonl examples/sample_outputs_candidate.jsonl --min-pass-rate 0.8 --max-drop 0.0 --max-new-failures 0 --report regression.json
```

### 4. Generate Outputs & Run Semantic Judge

Set only the provider key you intend to use (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, or `GEMINI_API_KEY`):

```bash
promptbench generate examples/sample_cases.jsonl generated.jsonl --provider openai --model gpt-4.1-mini --metrics metrics.json
promptbench compare-providers examples/sample_cases.jsonl --target openai:gpt-4.1-mini --target anthropic:claude-3-5-haiku-latest --max-tokens 1024 --report providers.json
promptbench judge examples/sample_cases.jsonl generated.jsonl --provider openai --model gpt-4.1-mini --report semantic-report.json
```

### 5. Evaluate RAG Retrieval & Faithfulness

Evaluate TF-IDF retrieval (`Precision@K`, `Recall@K`, `MRR`) and token-overlap faithfulness over local `.txt`/`.md` files:

```bash
promptbench rag examples/rag_cases.jsonl --docs ./examples/docs --top-k 3 --faithfulness-threshold 0.6 --report rag-report.json
```

### 6. Use from Python

```python
from promptbench import evaluate_all, load_cases, load_outputs, summarize

cases = load_cases("examples/sample_cases.jsonl")
outputs = load_outputs("examples/sample_outputs.jsonl")
results = evaluate_all(cases, outputs)
print(summarize(results))
```

See [docs/python-api.md](docs/python-api.md) for the full public API.

## Cross-Product Ecosystem

| Product | Role | Relationship to PromptBench Lite |
| --- | --- | --- |
| **PromptBench** | Full prompt authoring & experimentation studio | Exports `promptbench-lite/v1` JSON packages that PromptBench Lite imports cleanly (CLI, React, Streamlit). |
| **PromptBench Lite** | Lightweight evaluation toolkit, CLI, React & Streamlit workspaces | Evaluates deterministic rules, regressions, RAG, and semantic judge scores. |
| **Babel Translate** | Multilingual translation workflow | Complementary project; not bundled in this repository. |

See [docs/import-export.md](docs/import-export.md) for `promptbench-lite/v1` field preservation and compatibility details.

## Documentation Index

- [Documentation Home](docs/README.md)
- [Installation Guide](docs/installation.md)
- [CLI Reference](docs/cli-reference.md)
- [Python API Reference](docs/python-api.md)
- [Evaluation Guide](docs/evaluation-guide.md)
- [Providers & API Adapters](docs/providers.md)
- [RAG Evaluation Guide](docs/rag-guide.md)
- [Import, Export & Compatibility](docs/import-export.md)
- [Web & CLI Applications](docs/applications.md)
- [Architecture](docs/architecture.md)
- [Deployment](docs/deployment.md) ([Deployment Architecture Notes](docs/DEPLOYMENT_ARCHITECTURE.md))
- [Unified Identity & Cloud Sync](docs/unified-identity.md)
- [Phase 4 Production Readiness Guide](docs/phase4-production-readiness.md)
- [Troubleshooting](docs/troubleshooting.md)

## Known Limitations

- **Sequential provider requests:** `generate`, `compare-providers`, and `judge` issue requests sequentially; concurrency, streaming, and cost estimation are not implemented.
- **Deterministic checks are not truth proofs:** Passing phrase, regex, or length checks does not guarantee factual accuracy or safety.
- **Semantic judge is heuristic:** Scores (`0.0`–`1.0`) and `0.7` threshold are review signals from an LLM call, not verified ground truth.
- **RAG uses pure-stdlib TF-IDF & token overlap:** Great for zero-dependency baselines, but does not perform dense semantic embeddings or NLI entailment.
- **Browser & free-tier storage:** The React workspace stores data only in browser `localStorage` (`pb-workspace`), and free hosted Streamlit instances (such as Render free tier) use ephemeral disks. Always back up workspaces.

## Contributing & License

- Contributions are welcome! See [CONTRIBUTING.md](CONTRIBUTING.md).
- Licensed under the MIT License. See [LICENSE](LICENSE).
