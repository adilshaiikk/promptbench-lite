# Providers & API Adapters

PromptBench Lite supports three hosted LLM providers in Python using only `urllib.request` from the Python standard library, plus a keyless browser endpoint in the React workspace and an optional FastAPI Gemini proxy.

## Python Provider Adapters (`promptbench.providers`)

| Provider | Environment Variable | Endpoint | Default `max_tokens` |
| --- | --- | --- | --- |
| `openai` | `OPENAI_API_KEY` | `https://api.openai.com/v1/chat/completions` | None (omitted unless set) |
| `anthropic` | `ANTHROPIC_API_KEY` | `https://api.anthropic.com/v1/messages` | `1024` (`DEFAULT_ANTHROPIC_MAX_TOKENS`) |
| `gemini` | `GEMINI_API_KEY` | `https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent` | None (omitted unless set) |

### Authentication & Secret Handling

- Keys are read from environment variables (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`) or passed via `api_key=` in Python / session input in Streamlit.
- Keys are **never** written to JSON, CSV, or HTML reports.
- Model names are validated against path traversal (`..`, `/`, `\`, whitespace).

### Retries, Timeouts & Response Limits

- **Sequential execution:** Cases are sent one at a time.
- **Timeout:** Default `60.0` seconds per request (`timeout > 0`).
- **Max attempts:** `1`–`10` (default `3`).
- **Retryable errors:** `URLError`, `TimeoutError`, `OSError`, and HTTP status codes `429`, `500`, `502`, `503`, `504`. Permanent `4xx` errors (e.g., `400`, `401`, `403`, `404`) are **not** retried.
- **Backoff:** Honors numeric or HTTP-date `Retry-After` headers when valid; otherwise uses `retry_backoff * (2 ** attempt)` plus up to 10% jitter. All retry delays are capped at `30.0` seconds.
- **Response size limit:** Responses exceeding `2 MiB` (`2 * 1024 * 1024` bytes) raise `ProviderError`.

### Error Handling

All configuration, transport, HTTP, JSON decode, and empty/blocked response errors raise `ProviderError` (which the CLI catches and exits with code `2`). Invalid parameters (`temperature` outside `0`–`2`, `timeout <= 0`, `max_attempts` outside `1`–`10`, non-positive `max_tokens`) raise `ValueError`.

## React Workspace Keyless Generation (`src/App.jsx`)

- Calls Pollinations' OpenAI-compatible endpoint (`https://text.pollinations.ai/openai`) directly from the browser using `fetchWithRetry` (`timeoutMs: 25000`, `maxAttempts: 3`, `baseDelayMs: 1000`, `max_tokens: 700`).
- Offered models in UI: `openai-fast`, `openai`, `mistral`.
- Prompts are sent one at a time with a `1200ms` pause between requests.
- **Do not submit confidential or personal data** to this third-party, rate-limited endpoint.

## Optional Gemini FastAPI Service (`api/main.py`)

A standalone FastAPI service (`promptbench-lite[api]`) for server-side Gemini generation. The React frontend does **not** call this service.

- **Endpoints:**
  - `GET /health` → `{"status": "ok", "service": "promptbench-lite-api"}`
  - `POST /v1/generate` → Authenticated via `Authorization: Bearer <PROMPTBENCH_ACCESS_TOKEN>` (max `10` cases per request, `temperature` `0.0`–`2.0`, `max_tokens` `1`–`8192`).
- **Environment variables:**
  - `GEMINI_API_KEY` (required on server)
  - `PROMPTBENCH_ACCESS_TOKEN` (required bearer token; returns `503` if unset, `401` if invalid)
  - `CORS_ALLOWED_ORIGINS` (default: `https://promptbench-lite.amplify.app,http://localhost:5173`)
  - `PROMPTBENCH_MAX_CONCURRENCY` (default: `4`)
  - `PROMPTBENCH_RATE_LIMIT_MAX` (default: `30`) and `PROMPTBENCH_RATE_LIMIT_WINDOW` (default: `60`s)
  - `PROMPTBENCH_TRUSTED_PROXIES` (default empty/disabled; comma-separated IPs/CIDRs for `X-Forwarded-For` trust)
  - `PROMPTBENCH_GENERATE_TIMEOUT` (default: `60.0`s)
