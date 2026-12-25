"""Regression testing with configurable pass-rate, drop, and new-failure thresholds."""
from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Iterable

from .core import DataError, EvaluationResult, compare_results, summarize


def _validate_unit_float(value: float | None, name: str) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0.0 <= value <= 1.0:
        raise ValueError(f"{name} must be a finite number between 0.0 and 1.0")
    return float(value)


@dataclass(frozen=True)
class RegressionThresholds:
    """Thresholds controlling when a candidate evaluation is considered a regression."""

    min_pass_rate: float | None = None
    max_pass_rate_drop: float = 0.0
    max_new_failures: int = 0
    min_score: float | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "min_pass_rate", _validate_unit_float(self.min_pass_rate, "min_pass_rate"))
        drop = _validate_unit_float(self.max_pass_rate_drop, "max_pass_rate_drop")
        assert drop is not None
        object.__setattr__(self, "max_pass_rate_drop", drop)
        if isinstance(self.max_new_failures, bool) or not isinstance(self.max_new_failures, int) or self.max_new_failures < 0:
            raise ValueError("max_new_failures must be a non-negative integer")
        object.__setattr__(self, "min_score", _validate_unit_float(self.min_score, "min_score"))


@dataclass(frozen=True)
class RegressionReport:
    """Result of comparing candidate evaluation outcomes against a baseline and thresholds."""

    passed: bool
    baseline_summary: dict[str, int | float]
    candidate_summary: dict[str, int | float]
    pass_rate_delta: float
    regressed_cases: tuple[str, ...]
    recovered_cases: tuple[str, ...]
    violations: tuple[str, ...]
    thresholds: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["regressed_cases"] = list(self.regressed_cases)
        payload["recovered_cases"] = list(self.recovered_cases)
        payload["violations"] = list(self.violations)
        return payload


def evaluate_regression(
    baseline: Iterable[EvaluationResult],
    candidate: Iterable[EvaluationResult],
    thresholds: RegressionThresholds | None = None,
    *,
    candidate_score: float | None = None,
) -> RegressionReport:
    """Compare baseline and candidate results and enforce regression thresholds."""
    active_thresholds = thresholds or RegressionThresholds()
    baseline_list = list(baseline)
    candidate_list = list(candidate)
    if not baseline_list or not candidate_list:
        raise ValueError("Baseline and candidate results must not be empty")
    comparisons = compare_results(baseline_list, candidate_list)

    baseline_summary = summarize(baseline_list)
    candidate_summary = summarize(candidate_list)
    base_rate = float(baseline_summary["pass_rate"])
    cand_rate = float(candidate_summary["pass_rate"])
    delta = round(cand_rate - base_rate, 4)
    drop = round(base_rate - cand_rate, 4)

    regressed = tuple(row.id for row in comparisons if row.winner == "baseline")
    recovered = tuple(row.id for row in comparisons if row.winner == "candidate")

    violations: list[str] = []
    if active_thresholds.min_pass_rate is not None and cand_rate < active_thresholds.min_pass_rate:
        violations.append(
            f"Candidate pass rate {cand_rate:.4f} is below minimum threshold {active_thresholds.min_pass_rate:.4f}"
        )
    if drop > active_thresholds.max_pass_rate_drop + 1e-9:
        violations.append(
            f"Pass rate dropped by {drop:.4f} (max allowed drop {active_thresholds.max_pass_rate_drop:.4f})"
        )
    if len(regressed) > active_thresholds.max_new_failures:
        violations.append(
            f"Detected {len(regressed)} pass-to-fail regression(s): {', '.join(regressed)} "
            f"(max allowed {active_thresholds.max_new_failures})"
        )
    validated_score = _validate_unit_float(candidate_score, "candidate_score")
    if active_thresholds.min_score is not None:
        if validated_score is None:
            violations.append("min_score threshold configured, but candidate_score was not provided")
        elif validated_score < active_thresholds.min_score:
            violations.append(
                f"Candidate score {validated_score:.4f} is below minimum threshold {active_thresholds.min_score:.4f}"
            )

    return RegressionReport(
        passed=not violations,
        baseline_summary=baseline_summary,
        candidate_summary=candidate_summary,
        pass_rate_delta=delta,
        regressed_cases=regressed,
        recovered_cases=recovered,
        violations=tuple(violations),
        thresholds=asdict(active_thresholds),
    )


def load_results_from_report(path: str | Path) -> list[EvaluationResult]:
    """Load EvaluationResult items from a PromptBench JSON report file."""
    source = Path(path)
    try:
        payload = json.loads(source.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise DataError(f"Cannot read report {source}: {exc}") from exc

    if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
        raise DataError(f"{source}: report JSON must contain a 'results' list")

    results: list[EvaluationResult] = []
    seen: set[str] = set()
    for index, item in enumerate(payload["results"], 1):
        if not isinstance(item, dict):
            raise DataError(f"{source}: result {index} must be an object")
        case_id = item.get("id")
        if not isinstance(case_id, str) or not case_id.strip():
            raise DataError(f"{source}: result {index} needs a non-empty string id")
        if case_id in seen:
            raise DataError(f"{source}: duplicate result id {case_id!r}")
        seen.add(case_id)
        passed = item.get("passed")
        if not isinstance(passed, bool):
            raise DataError(f"{source}: result {case_id!r} passed must be a boolean")
        failures = item.get("failures", [])
        if not isinstance(failures, list) or any(not isinstance(f, str) for f in failures):
            raise DataError(f"{source}: result {case_id!r} failures must be a list of strings")
        output = item.get("output")
        if output is not None and not isinstance(output, str):
            raise DataError(f"{source}: result {case_id!r} output must be a string or null")
        results.append(EvaluationResult(case_id, passed, tuple(failures), output))
    return results
