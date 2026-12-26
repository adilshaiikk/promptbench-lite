# PromptBench Lite Documentation

Welcome to the PromptBench Lite (`v0.8.0`) documentation.

## Getting Started

- [Installation Guide](installation.md) — Python `>=3.10`, `pip` / `venv`, optional extras (`[dev]`, `[web]`, `[api]`), verification, and upgrades.
- [Applications Overview](applications.md) — Comparing the CLI, React web workspace (`src/App.jsx`), and Streamlit app (`web_app.py`).

## Core Usage & Reference

- [CLI Reference](cli-reference.md) — All `promptbench` subcommands (`run`, `compare`, `regress`, `generate`, `compare-providers`, `judge`, `rag`), flags, defaults, and exit codes.
- [Python API Reference](python-api.md) — Public exports from `promptbench`, dataclasses, functions, and exceptions (`DataError`, `ProviderError`).
- [Evaluation Guide](evaluation-guide.md) — Deterministic rules, comparison, regression gating, semantic judge, and JSON/CSV/HTML reports.
- [RAG Evaluation Guide](rag-guide.md) — Document chunking, TF-IDF retrieval, Precision@K, Recall@K, MRR, and faithfulness scoring.

## Providers, Data & Operations

- [Providers & API Adapters](providers.md) — OpenAI, Anthropic, Gemini adapters, React keyless Pollinations endpoint, and optional FastAPI service (`api/main.py`).
- [Import, Export & Compatibility](import-export.md) — Dataset formats, workspace backups (`promptbench-web-workspace`, `promptbench-project`), and `promptbench-lite/v1` compatibility.
- [Architecture](architecture.md) — Component boundaries, data flow, storage, and security model.
- [Deployment](deployment.md) — AWS Amplify static hosting, optional Streamlit/Render (`render.yaml`), optional FastAPI service, and CI workflows. Also see [Deployment Architecture](DEPLOYMENT_ARCHITECTURE.md).
- [Unified Identity & Cloud Sync](unified-identity.md) — Supabase PKCE auth, profile sync, consent-based migration, privacy, and account deletion.
- [Phase 4 Production Readiness Guide](phase4-production-readiness.md) — Complete production-readiness spec, security/privacy model, SMTP limits, backup/DR, deployment, troubleshooting, and operational runbook.
- [Troubleshooting](troubleshooting.md) — Common errors, exit codes, provider issues, and browser/SQLite recovery.
