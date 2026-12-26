# Python API Reference

All public symbols are exported from `promptbench` (`src/promptbench/__init__.py`).

Current package version: `promptbench.__version__` (`"0.8.0"`).

## Core Evaluation (`promptbench.core`)

### Classes & Exceptions

- `DataError(ValueError)`: Raised when input files, JSON/JSONL records, regex patterns, or report files are invalid.
- `TestCase(id: str, prompt: str, checks: dict[str, Any], tags: tuple[str, ...] = ())`: Immutable dataclass representing a test case.
- `EvaluationResult(id: str, passed: bool, failures: tuple[str, ...], output: str | None)`: Result of evaluating one output; provides `.to_dict()`.
- `ComparisonResult(id: str, baseline_passed: bool, candidate_passed: bool, winner: str, baseline_failures: tuple[str, ...], candidate_failures: tuple[str, ...])`: Side-by-side outcome (`winner` is `"candidate"`, `"baseline"`, or `"tie"`).

### Functions

- `load_cases(path: str | Path) -> list[TestCase]`: Load `.jsonl` or `.json` test cases (supports arrays, `cases`/`test_cases` wrappers, and `promptbench-lite/v1`).
- `extract_case_records(payload: Any) -> list[dict[str, Any]]`: Extract raw case dictionaries from parsed JSON payloads.
- `load_outputs(path: str | Path) -> dict[str, str]`: Load `{id, output}` records from `.jsonl`.
- `evaluate(case: TestCase, output: str | None) -> EvaluationResult`: Run deterministic checks on a single output.
- `evaluate_all(cases: Iterable[TestCase], outputs: dict[str, str]) -> list[EvaluationResult]`: Evaluate all cases against a mapping of outputs.
- `compare_results(baseline: Iterable[EvaluationResult], candidate: Iterable[EvaluationResult]) -> list[ComparisonResult]`: Compare two result sets with matching case IDs.
- `summarize(results: Iterable[EvaluationResult]) -> dict[str, int | float]`: Return `{"total", "passed", "failed", "pass_rate"}`.
- `write_csv_report(results: Iterable[EvaluationResult], path: str | Path) -> None`: Write CSV report with `sanitize_csv_cell`.
- `write_html_report(results: Iterable[EvaluationResult], path: str | Path, title: str = "PromptBench Lite report") -> None`: Write standalone HTML report.
- `sanitize_csv_cell(value: Any) -> str`: Prefix leading `=`, `+`, `-`, `@`, `\t`, `\r` with `'` to prevent CSV formula injection.
- `rubric_score(output: str, rubric: str, scorer: Callable[[str, str], float]) -> float`: Validate and return a `0.0`–`1.0` score from a user-supplied scorer function.

### Runnable Example

```python
from promptbench import (
    DataError,
    compare_results,
    evaluate_all,
    load_cases,
    load_outputs,
    summarize,
)

cases = load_cases("examples/sample_cases.jsonl")
baseline_outputs = load_outputs("examples/sample_outputs.jsonl")
candidate_outputs = load_outputs("examples/sample_outputs_candidate.jsonl")

baseline = evaluate_all(cases, baseline_outputs)
candidate = evaluate_all(cases, candidate_outputs)

print("Baseline:", summarize(baseline))
print("Candidate:", summarize(candidate))
for row in compare_results(baseline, candidate):
    print(row.id, row.winner, row.candidate_failures)
```

---

## Regression Gating (`promptbench.regression`)

- `RegressionThresholds(min_pass_rate: float | None = None, max_pass_rate_drop: float = 0.0, max_new_failures: int = 0, min_score: float | None = None)`
- `RegressionReport`: Dataclass with `passed`, `baseline_summary`, `candidate_summary`, `pass_rate_delta`, `regressed_cases`, `recovered_cases`, `violations`, `thresholds`, and `.to_dict()`.
- `evaluate_regression(baseline, candidate, thresholds=None, *, candidate_score=None) -> RegressionReport`
- `load_results_from_report(path: str | Path) -> list[EvaluationResult]`

```python
from promptbench import RegressionThresholds, evaluate_all, evaluate_regression, load_cases, load_outputs

cases = load_cases("examples/sample_cases.jsonl")
baseline = evaluate_all(cases, load_outputs("examples/sample_outputs.jsonl"))
candidate = evaluate_all(cases, load_outputs("examples/sample_outputs_candidate.jsonl"))

report = evaluate_regression(
    baseline,
    candidate,
    RegressionThresholds(min_pass_rate=0.5, max_pass_rate_drop=0.5, max_new_failures=1),
)
print(report.passed, report.violations)
```

---

## Providers (`promptbench.providers`)

- `ProviderError(RuntimeError)`: Raised on missing API keys, HTTP errors, invalid JSON, or empty/blocked responses.
- `GenerationRecord(id, provider, model, output, latency_ms, input_tokens=None, output_tokens=None)` (has `.to_dict()`).
- `ProviderTarget(provider, model, label=None, temperature=None, max_tokens=None)` (`.target_id`).
- `parse_provider_target(spec: str | tuple[str, str] | ProviderTarget) -> ProviderTarget`
- `generate_outputs(cases, provider, model, temperature=0.0, timeout=60.0, max_attempts=3, retry_backoff=1.0, max_tokens=None, api_key=None, cancel_event=None) -> list[GenerationRecord]`
- `compare_providers(cases, targets, *, temperature=0.0, timeout=60.0, max_attempts=3, retry_backoff=1.0, max_tokens=None, runner=None, continue_on_error=False) -> dict[str, Any]`
- `write_generation_files(records, outputs_path, metrics_path=None) -> None`

---

## Semantic Judge (`promptbench.semantic`)

- `SemanticResult(id, score, correctness, relevance, completeness, groundedness, explanation, flags)` (has `.to_dict()`).
- `load_references(path: str | Path) -> dict[str, str]`
- `evaluate_semantically(cases, outputs, provider, model, rubric=..., references=None, temperature=0.0, timeout=60.0, max_attempts=3, retry_backoff=1.0, generator=generate_outputs) -> list[SemanticResult]`
- `summarize_semantic(results: list[SemanticResult]) -> dict[str, float | int]`

---

## RAG Evaluation (`promptbench.rag`)

- Classes: `DocumentChunk`, `RAGCase`, `RAGEvalResult`, `TfidfRetriever`
- Functions: `tokenize`, `chunk_text`, `precision_at_k`, `recall_at_k`, `reciprocal_rank`, `mean_reciprocal_rank`, `retrieval_precision`, `context_recall`, `faithfulness_score`, `groundedness_score` (alias of `faithfulness_score`), `load_rag_cases`, `evaluate_rag_case`, `evaluate_rag`, `summarize_rag`

See [RAG Evaluation Guide](rag-guide.md) for runnable Python examples.
