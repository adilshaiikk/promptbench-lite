# Evaluation Guide

PromptBench Lite combines fast deterministic rules, regression gating, side-by-side comparison, and optional LLM-as-a-judge semantic scoring.

## Deterministic Checks

In `promptbench.core.evaluate`, each `TestCase.checks` dictionary supports six rule types:

| Check Key | Aliases Accepted | Behavior |
| --- | --- | --- |
| `must_contain` | `required` | Case-insensitive (`casefold()`) substring check for every listed phrase. |
| `must_not_contain` | `forbidden` | Case-insensitive (`casefold()`) substring check; fails if any phrase appears. |
| `matches_regex` | `regex` | `re.search(pattern, output)` must match every pattern. |
| `must_not_match_regex` | `forbiddenRegex` | `re.search(pattern, output)` must not match any pattern. |
| `min_chars` | `minChars` | `len(output) >= min_chars` (non-negative integer). |
| `max_chars` | `maxChars` | `len(output) <= max_chars` (non-negative integer; `min_chars <= max_chars`). |

If an output is missing (`None`), `evaluate()` immediately returns `passed=False` with failure `("Missing output",)`.

### Example Case (`examples/sample_cases.jsonl`)

```json
{"id":"support-001","prompt":"Explain how to reset a password safely.","checks":{"must_contain":["reset"],"must_not_contain":["send me your password"],"matches_regex":["(?i)account|password"],"min_chars":40,"max_chars":500}}
```

## Comparison & Regression Gating

`promptbench compare` and `promptbench regress` compare baseline and candidate `EvaluationResult` sets with identical case IDs:

- **Winner per case:** `"candidate"` if candidate passes and baseline fails; `"baseline"` if baseline passes and candidate fails; `"tie"` if both pass or both fail.
- **Regression thresholds (`RegressionThresholds`):**
  - `min_pass_rate`: Minimum candidate pass rate (`0.0`–`1.0`, optional).
  - `max_pass_rate_drop`: Maximum allowed drop `baseline_pass_rate - candidate_pass_rate` (default `0.0`).
  - `max_new_failures`: Maximum allowed pass-to-fail regressions (default `0`).
  - `min_score` (Python API): Optional minimum `candidate_score` (`0.0`–`1.0`).

When any threshold is violated, `promptbench regress` (or `compare --fail-on-regression`) exits with code `1` for CI/CD gating.

## Semantic Judge (`promptbench judge`)

`promptbench.semantic.evaluate_semantically` sends each `(prompt, output, rubric, optional reference)` to a judge model and expects a JSON object with:

- `correctness` (`0.0`–`1.0`)
- `relevance` (`0.0`–`1.0`)
- `completeness` (`0.0`–`1.0`)
- `groundedness` (`0.0`–`1.0`, included in overall `score` only when `--references` provides a reference for that case ID)
- `explanation` (short string)
- `flags` (list of strings noting unsupported claims or concerns)

The overall `score` is the arithmetic mean of `(correctness, relevance, completeness)`—or all four dimensions when a reference is supplied—rounded to 4 decimal places. `summarize_semantic()` counts `below_threshold` as results with `score < 0.7`.

## Report Formats

- **JSON (`--report`):** Structured `summary` and `results` array (or `RegressionReport` / comparison / semantic / RAG structure).
- **CSV (`--csv`):** Columns `id`, `passed`, `failures` (joined with `" | "`), and `output`. All text cells are passed through `sanitize_csv_cell()`, prefixing leading `=`, `+`, `-`, `@`, `\t`, or `\r` with `'` to prevent spreadsheet formula injection.
- **HTML (`--html`):** Standalone responsive HTML table with HTML-escaped IDs, failures, and outputs.

## Limitations

- Deterministic checks verify structural/lexical constraints only; passing does not prove factual accuracy or safety.
- Semantic judge calls incur provider API costs, execute sequentially, and can make mistakes—treat scores and flags as review signals rather than verified truth.
