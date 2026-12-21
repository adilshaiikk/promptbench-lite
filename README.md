# PromptBench Lite

A lightweight toolkit for repeatable prompt evaluation across hosted LLM providers.

It runs saved test prompts against a selected model, stores outputs, captures latency and token usage when returned by the provider, and evaluates responses with deterministic checks. Provider calls use Python's standard library; no SDK dependency is required.

## Features
- OpenAI, Anthropic, and Google Gemini API adapters.
- API keys read from environment variables, never stored in test data or reports.
- Generate JSONL model outputs from a JSONL test dataset.
- Capture per-case latency and provider-reported input/output token counts.
- Phrase, regex, and character-length checks; tagged cases; baseline comparison; JSON/CSV/HTML reports.
- No mandatory runtime dependencies.

## Install
Python 3.10+:
```bash
git clone https://github.com/adilshaiikk/promptbench-lite.git
cd promptbench-lite
python -m pip install -e .
```

## Configure API keys
Set only the key for the provider you use. Never commit keys.
```bash
export OPENAI_API_KEY="your-key"
export ANTHROPIC_API_KEY="your-key"
export GEMINI_API_KEY="your-key"
```
On Windows PowerShell use `$env:OPENAI_API_KEY="your-key"` (and corresponding names for the other providers). The environment variable names are `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, and `GEMINI_API_KEY`.

## Dataset
Each line is a JSON object:
```json
{"id":"support-01","prompt":"Explain a safe password reset.","tags":["support","safety"],"checks":{"must_contain":["reset"],"must_not_contain":["send me your password"],"min_chars":30,"max_chars":500}}
```

## Generate outputs
```bash
promptbench generate cases.jsonl openai.jsonl --provider openai --model gpt-4.1-mini --metrics openai-metrics.json
promptbench generate cases.jsonl anthropic.jsonl --provider anthropic --model claude-3-5-haiku-latest --metrics anthropic-metrics.json
promptbench generate cases.jsonl gemini.jsonl --provider gemini --model gemini-2.0-flash --metrics gemini-metrics.json
```
The command sends one sequential request per case and may incur API charges. Check current provider model availability and pricing before use. Model IDs are passed directly to the provider. Optional flags: `--temperature` (default 0.0) and `--timeout` (default 60 seconds).

## Evaluate and compare
```bash
promptbench run cases.jsonl openai.jsonl --report report.json --csv report.csv --html report.html
promptbench compare cases.jsonl baseline.jsonl candidate.jsonl --report comparison.json
promptbench run cases.jsonl openai.jsonl --tag safety --tag support
```
Run exits 0 when all selected cases pass, 1 when any fail, 2 on invalid input or provider/configuration error. Compare exits 0 on completion and 2 on invalid input.

## Metrics and limitations
Metrics include provider, model, per-case observed latency, and token counts when the provider returns them. Cost is not calculated because pricing changes and varies by model and account terms. Requests are sequential; retries, concurrency, streaming, and automatic rate-limit handling are not implemented. A failed request stops generation. API keys are not written to generated files. Deterministic checks cannot establish factual accuracy or safety beyond explicit rules; semantic scoring remains a user-supplied hook.

## Development
```bash
python -m pip install -e ".[dev]"
python -m pytest
```
GitHub Actions tests Python 3.10–3.13.

## License
MIT. See [LICENSE](LICENSE).
