# Deployment

PromptBench Lite supports static frontend hosting on AWS Amplify, optional Streamlit hosting (e.g., Render or Streamlit Community Cloud), and an optional standalone FastAPI service. For a detailed topology analysis, see [Deployment Architecture](DEPLOYMENT_ARCHITECTURE.md).

## 1. Production React Workspace (AWS Amplify)

- **Live URL:** [https://promptbench-lite.amplify.app/](https://promptbench-lite.amplify.app/)
- **Manifest:** `amplify.yml`
  - `preBuild`: `npm ci`
  - `build`: `npm run build`
  - `artifacts.baseDirectory`: `dist`
- Calls Pollinations directly from the browser; requires no backend server or secrets.

## 2. Optional Streamlit Web App (Render / Community Cloud)

- **Manifest:** `render.yaml` (Blueprint for Render Web Service `promptbench-lite`)
  - **Build:** `python -m pip install -r requirements.txt`
  - **Start:** `streamlit run web_app.py --server.address 0.0.0.0 --server.port $PORT --server.headless true`
  - **Health check:** `/_stcore/health`
  - **Python version:** `3.12.8`
- **Storage note:** SQLite defaults to `.promptbench/workspace.sqlite3` (override with `PROMPTBENCH_DB_PATH`). Render's free tier uses an ephemeral filesystem, so workspace data can be lost on redeploy/restart. Live Render deployment status is not verified by CI; treat `render.yaml` as an optional blueprint.
- **Streamlit Community Cloud:** Connect the GitHub repo, select branch `main` and entrypoint `web_app.py`.

## 3. Optional Gemini FastAPI Service (`api/main.py`)

Not currently deployed in `render.yaml` or `amplify.yml`. To deploy separately:

```bash
uvicorn api.main:app --host 0.0.0.0 --port $PORT
```

Configure `GEMINI_API_KEY`, `PROMPTBENCH_ACCESS_TOKEN`, and optionally `CORS_ALLOWED_ORIGINS`, `PROMPTBENCH_MAX_CONCURRENCY`, `PROMPTBENCH_RATE_LIMIT_MAX`, `PROMPTBENCH_RATE_LIMIT_WINDOW`, `PROMPTBENCH_TRUSTED_PROXIES`, and `PROMPTBENCH_GENERATE_TIMEOUT`.

## 4. CI/CD Workflows (`.github/workflows/`)

- `ci.yml`:
  - `web-smoke`: Installs `.[web]` and `pytest`, runs `compileall` on `web_app.py`, and runs `tests/test_web_app.py`.
  - `test`: Matrix across Python `3.10`, `3.11`, `3.12`, `3.13` installing `.[dev,api]`, running `pytest --ignore=tests/test_web_app.py`, and validating `python -m build` + `twine check dist/*` on Python `3.13`.
  - `frontend-build`: Runs `npm ci`, `node --test tests/frontend.test.mjs`, and `npm run build` on Node `20`.
- `publish.yml`: Triggered on GitHub Releases; verifies the git tag matches `pyproject.toml` `version` (`v0.8.0`), builds distributions, and publishes to PyPI via Trusted Publishing (OIDC).
- `verify-v07.yml`: Full test matrix (`[dev,api,web]`) and package build check.
