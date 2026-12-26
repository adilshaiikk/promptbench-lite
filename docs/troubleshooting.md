# Troubleshooting

## CLI & Python Errors

### `promptbench: error: Missing API key: set the OPENAI_API_KEY environment variable or pass api_key`
- Ensure the matching environment variable (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, or `GEMINI_API_KEY`) is exported in the active shell before running `generate`, `compare-providers`, or `judge`.

### Exit code `1` from `promptbench run`, `regress`, or `rag`
- Exit code `1` is expected when a deterministic check fails (`run`), a regression threshold is violated (`regress` / `compare --fail-on-regression`), or a RAG case scores below `--faithfulness-threshold` (`rag`). Inspect the printed JSON report or `--report` file for case-level failure details.

### Exit code `2` from `promptbench`
- Indicates invalid input data (`DataError`), provider/API failure (`ProviderError`), missing file (`OSError`), or invalid numeric flag (`ValueError`).
- Common causes:
  - Duplicate `id` values in cases or outputs.
  - Invalid regex in `matches_regex` / `must_not_match_regex`.
  - `min_chars > max_chars`.
  - `compare` / `regress` called with baseline and candidate files that have different test case IDs.

### `No test cases matched tags`
- When using `promptbench run --tag <tag>`, at least one test case in the dataset must include that tag.

## Provider & Network Issues

- **HTTP 401 / 403:** Permanent 4xx errors are not retried. Verify your API key and account permissions.
- **HTTP 429 / 5xx:** Retried up to `--max-attempts` (default `3`, max `10`) with exponential backoff capped at `30s`. Increase `--max-attempts` or `--timeout` if needed.
- **Pollinations rate limit in React workspace:** The free browser endpoint (`https://text.pollinations.ai/openai`) is rate-limited by Pollinations. Wait a minute and retry, or use the CLI/Streamlit with your own provider key.

## Web Workspace & Storage Issues

- **React workspace data disappeared:** Browser `localStorage` (`pb-workspace`) is tied to the browser profile and origin. Restore from a `promptbench-workspace.json` backup via **Test cases → Restore backup**.
- **Streamlit workspace data lost on Render:** Render's free tier uses an ephemeral disk. Use **Download project backup** (`promptbench-project` JSON) or mount a persistent disk and set `PROMPTBENCH_DB_PATH`.
- **`Import failed` on `promptbench-lite/v1`:** Ensure the file is UTF-8 `.json`, has unique non-empty `id` values, and contains either a `cases` array or `promptA`/`promptB`.
