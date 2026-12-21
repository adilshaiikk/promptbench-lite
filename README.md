# PromptBench Lite

A lightweight, provider-agnostic toolkit for repeatable prompt-output checks.

PromptBench Lite helps developers and AI trainers make prompt changes measurable. Store test cases in JSONL, evaluate saved model outputs with deterministic checks, and generate a JSON report. It does not require an API key, call a model, or send data to an external service.

## Features

- JSONL test cases and model outputs, kept separate from provider integrations.
- Required and forbidden phrase checks (case-insensitive).
- Regular-expression allow and deny checks.
- Minimum and maximum character limits.
- Clear per-case failures and machine-readable JSON reports.
- Python API and command-line interface.
- No runtime dependencies.

## Quick start

Requires Python 3.10 or newer.

```bash
git clone https://github.com/adilshaiikk/promptbench-lite.git
cd promptbench-lite
python -m pip install -e .
```

Run the included example:

```bash
promptbench run examples/sample_cases.jsonl examples/sample_outputs.jsonl --report report.json
```

The command prints a JSON summary and writes the full report to `report.json`. It exits with status code `0` when every case passes, `1` when one or more cases fail, and `2` when input data is invalid or cannot be read.

## Test case format

Each non-empty line in the cases file must be a JSON object with a unique `id`, a `prompt` string, and an optional `checks` object.

```json
{"id":"greeting-01","prompt":"Greet the user briefly.","checks":{"must_contain":["hello"],"must_not_contain":["guaranteed"],"min_chars":5,"max_chars":120}}
```

Supported checks:

| Check | Meaning |
|---|---|
| `must_contain` | Every listed phrase must appear (case-insensitive). |
| `must_not_contain` | None of the listed phrases may appear (case-insensitive). |
| `matches_regex` | Every regular expression must match the output. |
| `must_not_match_regex` | No listed regular expression may match the output. |
| `min_chars` | Output must contain at least this many characters. |
| `max_chars` | Output must contain no more than this many characters. |

Regular expressions use Python's `re` syntax. Invalid patterns and invalid check types are rejected while loading the test cases.

## Model output format

Provide one JSON object per line in a separate file:

```json
{"id":"greeting-01","output":"Hello! How can I help?"}
```

The `id` must match a test case ID. Missing outputs fail their corresponding cases. Extra output IDs are ignored. This separation lets you use any model or provider without coupling the test runner to a particular API.

## Python usage

```python
from promptbench import evaluate, load_cases, load_outputs

cases = load_cases("examples/sample_cases.jsonl")
outputs = load_outputs("examples/sample_outputs.jsonl")

for case in cases:
    result = evaluate(case, outputs.get(case.id))
    print(result.id, result.passed, result.failures)
```

## Development

```bash
python -m pip install -e ".[dev]"
python -m pytest
```

The project uses GitHub Actions to run the test suite on Python 3.10–3.13 for pushes and pull requests.

## Scope and limitations

- Checks are deterministic string, regex, and length checks; they do not determine whether an answer is factually correct or semantically helpful.
- Model calls and provider credentials are intentionally outside the package.
- Character limits use Python string length (Unicode code points), not token counts or encoded byte length.

## Roadmap

- [x] Required and forbidden phrase checks.
- [x] Minimum and maximum character checks.
- [x] Regular-expression checks.
- [x] JSON report and command-line interface.
- [ ] CSV report export.
- [ ] Optional provider adapters.
- [ ] Semantic evaluation hooks with explicit scoring rubrics.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT. See [LICENSE](LICENSE).
