# PromptBench Lite

A lightweight toolkit for repeatable prompt evaluation across hosted LLM providers.

## Capabilities
- Generate outputs with OpenAI, Anthropic, and Gemini.
- Deterministic phrase, regex, and length checks.
- Compare baseline and candidate outputs.
- Model-assisted semantic scoring for correctness, relevance, completeness, and (when references are supplied) groundedness.
- Judge explanations and flags for potential unsupported claims.
- JSON, CSV, and HTML deterministic reports; JSON semantic-judge reports.
- API keys are read from environment variables and are never written to reports.

## Install
Python 3.10+:
```bash
pip install -e .
```

## API keys
Set `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, or `GEMINI_API_KEY` in your environment. Never commit credentials.

## Dataset format
One JSON object per line:
```json
{"id":"support-01","prompt":"Explain a safe password reset.","tags":["support","safety"],"checks":{"must_contain":["reset"],"min_chars":30}}
```
Reference file for groundedness checks:
```json
{"id":"support-01","reference":"The verified policy says users must use the account recovery page."}
```

## Generate and evaluate
Generate candidate answers:
```bash
promptbench generate cases.jsonl answers.jsonl --provider openai --model gpt-4.1-mini --metrics metrics.json
```
Run deterministic checks:
```bash
promptbench run cases.jsonl answers.jsonl --report report.json --html report.html
```
Run semantic evaluation with a judge model:
```bash
promptbench judge cases.jsonl answers.jsonl --provider openai --model gpt-4.1-mini --references references.jsonl --report semantic-report.json
```
Omit `--references` to score correctness, relevance, and completeness without claiming reference-grounded verification. Use `--rubric "..." ` to supply a domain-specific rubric.

The judge is another model call and incurs API charges. Use a separate, trusted reference dataset for groundedness. The judge can make mistakes, so treat scores and flags as review signals, not proof that a response is factual or hallucination-free. The tool does not independently verify claims against the internet or external databases.

## Score interpretation
Each dimension is scored from 0.0 to 1.0. The overall score is the mean of correctness, relevance, and completeness; groundedness is included when a reference is provided. Scores below 0.7 are counted in the report as below threshold. This is a configurable heuristic, not a calibrated benchmark.

## Limitations
Requests are sequential. Bounded retries are supported for transient network errors, HTTP 429, and selected 5xx responses; permanent 4xx errors are not retried. Retry delays honor a valid Retry-After header and are capped at 30 seconds. Concurrency, streaming, and cost estimation are not implemented. Model identifiers and provider pricing/availability can change; check provider documentation before running paid evaluations. Semantic judging is probabilistic and sensitive to rubric and reference quality.

## Development
```bash
pip install -e ".[dev]"
pytest
```
GitHub Actions tests Python 3.10–3.13.

## License
MIT. See [LICENSE](LICENSE).
