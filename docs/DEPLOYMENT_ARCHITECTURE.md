# Deployment Architecture

This document evaluates deployment options for PromptBench Lite's web services and records the recommended architecture.

## Current Repository Deployment State

Inspecting the repository manifests and entrypoints confirms that **FastAPI is not currently deployed anywhere**:

| Component | Entrypoint / Build | Current Deployment Manifest | Health Endpoint |
| --- | --- | --- | --- |
| **Streamlit Web App** | `web_app.py` (`promptbench-lite[web]`) | `render.yaml` (Render Web Service `promptbench-lite`) | `/_stcore/health` |
| **React Web Workspace** | `src/` (`npm run build` -> `dist/`) | `amplify.yml` (AWS Amplify static hosting) | Static CDN / `/` |
| **Optional Gemini FastAPI Service** | `api/main.py` (`promptbench-lite[api]`) | **None** (not in `render.yaml` or `amplify.yml`) | `/health` |

Specifically:
- `render.yaml` installs `requirements.txt` (`-e .`, `streamlit>=1.36`, `altair>=5.0`), runs `streamlit run web_app.py --server.address 0.0.0.0 --server.port $PORT --server.headless true`, and sets `healthCheckPath: /_stcore/health`. It does **not** install `fastapi`/`uvicorn` or expose `/v1/generate`.
- `amplify.yml` builds the static React/Vite workspace (`https://promptbench-lite.amplify.app`), which calls Pollinations directly from the browser and does not call `/v1/generate`.
- `api/main.py` provides an optional, standalone FastAPI service (`GET /health`, `POST /v1/generate`) for server-side Gemini generation protected by `PROMPTBENCH_ACCESS_TOKEN`.

---

## Option A: Separate Render Services (Recommended)

Deploy the **Streamlit UI** (`web_app.py`) and the **FastAPI backend** (`api/main.py`) as two independent Render web services, alongside the existing Amplify static React frontend if used.

### Service Topology

1. **Streamlit Service (`promptbench-lite`)**
   - **Start command:** `streamlit run web_app.py --server.address 0.0.0.0 --server.port $PORT --server.headless true`
   - **Dependencies:** `promptbench-lite[web]` (`requirements.txt`)
   - **Health check:** `GET /_stcore/health` -> `200`
   - **Environment variables:**
     - `PYTHON_VERSION=3.12.8`
     - `PROMPTBENCH_DB_PATH` (optional; defaults to `.promptbench/workspace.sqlite3`)
   - **URL:** `https://<streamlit-service>.onrender.com`

2. **FastAPI Service (`promptbench-lite-api`)**
   - **Start command:** `uvicorn api.main:app --host 0.0.0.0 --port $PORT`
   - **Dependencies:** `promptbench-lite[api]` (`fastapi>=0.115,<1`, `uvicorn[standard]>=0.30,<1`)
   - **Health check:** `GET /health` -> `200` (`{"status": "ok", "service": "promptbench-lite-api"}`)
   - **Environment variables (private service settings):**
     - `GEMINI_API_KEY`: server-side Gemini provider key (never exposed to clients)
     - `PROMPTBENCH_ACCESS_TOKEN`: strong bearer token required by `POST /v1/generate`
     - `CORS_ALLOWED_ORIGINS`: comma-separated allowed browser origins (defaults in `api/main.py` to `https://promptbench-lite.amplify.app,http://localhost:5173`; add the Streamlit origin if browser-side calls from it are ever added)
     - `PROMPTBENCH_MAX_CONCURRENCY` (optional, default `4`)
     - `PROMPTBENCH_RATE_LIMIT_MAX` (optional, default `30`)
     - `PROMPTBENCH_RATE_LIMIT_WINDOW` (optional, default `60`)
     - `PROMPTBENCH_TRUSTED_PROXIES` (optional, default empty/disabled): comma-separated IP addresses or CIDRs of trusted reverse proxies. `X-Forwarded-For` is ignored unless `request.client.host` matches this allowlist; when matched, the right-most untrusted valid IP is used for rate limiting.
     - `PROMPTBENCH_GENERATE_TIMEOUT` (optional, default `60.0` seconds): request timeout for `POST /v1/generate`. When exceeded, a cooperative `threading.Event` cancels pending cases and retry backoffs immediately, while an already in-flight `urllib` socket read finishes within its per-request socket timeout (`45.0`s).
   - **URL:** `https://<api-service>.onrender.com`

### Pros
- **Process and runtime isolation:** Streamlit runs a Tornado + WebSocket server while FastAPI runs an ASGI server (`uvicorn`). Keeping them in separate services matches Render's single-`$PORT` Python web service model without custom reverse proxies or process supervisors.
- **Independent health checks:** Render monitors `/_stcore/health` on the Streamlit service and `/health` on the FastAPI service independently, preventing UI cold starts or WebSocket issues from failing API health probes (and vice versa).
- **Least-privilege secret isolation:** `GEMINI_API_KEY` and `PROMPTBENCH_ACCESS_TOKEN` exist only in the FastAPI service environment. The Streamlit app (which accepts user-supplied keys per session) never has access to server-wide Gemini credentials.
- **Clean dependency and scaling boundaries:** Each service installs only its own extras (`[web]` vs `[api]`) and can be scaled, restarted, or disabled independently.
- **Explicit CORS boundary:** `api/main.py` already configures `CORSMiddleware` via `CORS_ALLOWED_ORIGINS` with `allow_credentials=False` and `GET`/`POST`/`OPTIONS` methods.

### Cons
- Two Render services to configure and monitor (two URLs, two deploy lifecycles).
- Cross-origin requests from browser clients require keeping `CORS_ALLOWED_ORIGINS` aligned with deployed frontend origins.
- On Render free tier, each service sleeps independently when idle, so both may experience cold starts.

---

## Option B: Single Unified Deployment

Run both Streamlit (`web_app.py`) and FastAPI (`api/main.py`) inside a single Render service (for example, a Docker container with Nginx/Caddy routing `/v1/*` and `/health` to `uvicorn` and `/` + `/_stcore/*` to `streamlit`, supervised by `supervisord` or a wrapper script).

### Pros
- Single public origin and URL (no cross-origin CORS configuration required if served from the same host).
- Single Render service entry to manage.

### Cons
- **Does not fit Render's native `python` runtime:** Render's `python` runtime expects one process bound to `$PORT`. Supporting both servers requires switching to a Dockerized multi-process setup with a reverse proxy and process manager.
- **Fragile routing and WebSocket handling:** Streamlit relies on `/_stcore/stream` WebSockets and relative asset paths; misconfigured reverse-proxy rules easily break Streamlit UI sessions or health checks.
- **Shared blast radius for secrets and crashes:** `GEMINI_API_KEY` and `PROMPTBENCH_ACCESS_TOKEN` would live in the same container/environment as the public Streamlit UI, increasing credential exposure risk if a UI dependency or state bug is exploited.
- **Coupled restarts and noisy health checks:** A single `healthCheckPath` can only verify one subsystem directly unless a custom composite health endpoint is built; restarting one process disrupts the other.

---

## Recommendation

**Adopt Option A (Separate Render Services).**

### Technical Justification
1. **Native platform alignment:** Both `web_app.py` (Streamlit) and `api/main.py` (FastAPI/Uvicorn) run cleanly on Render's standard Python runtime with a single `$PORT` and zero proxy boilerplate.
2. **Existing codebase readiness:** `api/main.py` is already architected as a standalone microservice with `CORS_ALLOWED_ORIGINS`, bearer-token auth (`PROMPTBENCH_ACCESS_TOKEN`), per-client rate limiting, bounded concurrency (`_generate_semaphore`), and its own `/health` endpoint.
3. **Security isolation:** Keeping `GEMINI_API_KEY` and `PROMPTBENCH_ACCESS_TOKEN` strictly on the FastAPI service prevents the Streamlit demo UI from sharing process memory or environment variables with privileged server credentials.
4. **Independent verification:** Each service can be smoke-tested against its own contract using [`scripts/smoke_live.py`](../scripts/smoke_live.py) (`--streamlit-url` for `/_stcore/health`, `--api-url` for `/health` and `/v1/generate`).

### Live Smoke Testing Notes

- **Public vs. authenticated checks:** `GET /_stcore/health`, `GET /health`, and the unauthenticated `POST /v1/generate` check (expecting `401`) do not invoke Gemini. When `PROMPTBENCH_ACCESS_TOKEN` is set alongside `--api-url`, the script also runs an authenticated `POST /v1/generate` check (`max_tokens=8`), which **can consume Gemini API quota** and is not entirely cost-free.
- **Rate-limit probing is opt-in:** `--check-rate-limit` is disabled by default so routine smoke runs do not spam the endpoint; when enabled, it sends invalid `{}` payloads (`422` until `429`) without invoking Gemini.
- **Credential handling:** `PROMPTBENCH_ACCESS_TOKEN` is read from the environment and bearer tokens are never logged. Base URLs with embedded credentials (`user:pass@host`), query strings, or fragments are rejected.
