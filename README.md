# PromptBench Lite

A lightweight, provider-agnostic toolkit for repeatable prompt-output evaluation.

PromptBench Lite makes prompt changes measurable using saved JSONL datasets and deterministic checks. It does not call external models or require API keys.

## Features

- Required and forbidden phrase checks (case-insensitive).
- Regex allow/deny checks and character limits.
- Reusable test cases with tags.
- Compare baseline and candidate prompt outputs against identical test cases.
- JSON, CSV, and standalone HTML reports.
- Python API and CLI; no runtime dependencies.
- Optional semantic-scoring hook for a scorer supplied by your application.

## Install

Requires Python 3.10+.

```bash
git clone https://github.com/adilshaiikk/promptbench-lite.git
cd promptbench-lite
python -m pip install -e .
```

## Data format

Cases file (one JSON object per line):

```json
{"id":"support-01","prompt":"Explain a safe password reset.","tags":["support","safety"],"checks":{"must_contain":["reset"],"must_not_contain":["send me your password"],"matches_regex":["(?i)account|password"],"min_chars":30,"max_chars":500}}
```

Outputs file:

```json
{"id":"support-01","output":"Open the account sign-in page and choose the password reset option."}
```

Supported checks: `must_contain`, `must_not_contain`, `matches_regex`, `must_not_match_regex`, `min_chars`, and `max_chars`.

## CLI

Run one output set and generate JSON, CSV, and HTML:

```bash
promptbench run examples/sample_cases.jsonl examples/sample_outputs.jsonl --report report.json --csv report.csv --html report.html
```

Filter by one or more tags:

```bash
promptbench run cases.jsonl outputs.jsonl --tag safety --tag support
```

Compare baseline and candidate outputs:

```bash
promptbench compare examples/sample_cases.jsonl examples/sample_outputs.jsonl examples/sample_outputs_candidate.jsonl --report comparison.json
```

Comparison uses the same test cases for both output sets. A case is a candidate win when the candidate passes and the baseline fails; a baseline win is the reverse; all other cases are ties. It reports pass rates and per-case failures. It does not claim statistical significance.

Exit codes for `run`: 0 all selected cases pass, 1 at least one fails, 2 invalid or unreadable input. Comparison exits 0 when comparison completed and 2 for invalid input.

## Python API

```python
from promptbench import load_cases, load_outputs, evaluate_all, compare_results

cases = load_cases("cases.jsonl")
baseline = evaluate_all(cases, load_outputs("baseline.jsonl"))
candidate = evaluate_all(cases, load_outputs("candidate.jsonl"))
for row in compare_results(baseline, candidate):
    print(row.id, row.winner)
```

### Semantic scoring hook

PromptBench Lite does not ship a hidden model judge. Applications can supply their own scorer:

```python
from promptbench import rubric_score

score = rubric_score(
    "The answer to evaluate",
    "Accurately answers the question and cites uncertainty.",
    lambda output, rubric: 0.9,  # replace with your evaluator
)
```

The scorer must return a number between 0 and 1. Model provider calls, API keys, and evaluator reliability remain the application's responsibility.

## Reports and limitations

HTML reports escape output content before rendering. CSV and HTML are convenience exports of deterministic evaluation results. Character limits count Python Unicode code points, not tokens. Deterministic checks cannot establish factual accuracy, helpfulness, or safety beyond the explicit rules supplied.

## Development

```bash
python -m pip install -e ".[dev]"
python -m pytest
```

GitHub Actions tests Python 3.10–3.13.

## License

MIT. See [LICENSE](LICENSE).
