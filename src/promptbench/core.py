"""Core data loading and deterministic prompt-output evaluation."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Iterable


class DataError(ValueError):
    """Raised when a test-case or output JSONL file is invalid."""


@dataclass(frozen=True)
class TestCase:
    """A single deterministic evaluation case."""

    id: str
    prompt: str
    checks: dict[str, Any]


@dataclass(frozen=True)
class EvaluationResult:
    """Evaluation outcome for one test case."""

    id: str
    passed: bool
    failures: tuple[str, ...]
    output: str | None

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable representation."""
        result = asdict(self)
        result["failures"] = list(self.failures)
        return result


def _read_jsonl(path: str | Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    source = Path(path)
    try:
        lines = source.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        raise DataError(f"Cannot read {source}: {exc}") from exc

    for line_number, raw in enumerate(lines, start=1):
        if not raw.strip():
            continue
        try:
            item = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise DataError(
                f"{source}:{line_number}: invalid JSON: {exc.msg}"
            ) from exc
        if not isinstance(item, dict):
            raise DataError(f"{source}:{line_number}: each JSONL record must be an object")
        records.append(item)
    return records


def _string_list(value: Any, field: str, case_id: str) -> list[str]:
    if not isinstance(value, list) or any(not isinstance(x, str) for x in value):
        raise DataError(f"Case {case_id!r}: {field} must be a list of strings")
    return value


def load_cases(path: str | Path) -> list[TestCase]:
    """Load and validate test cases from JSONL."""
    cases: list[TestCase] = []
    seen: set[str] = set()
    for index, item in enumerate(_read_jsonl(path), start=1):
        case_id = item.get("id")
        prompt = item.get("prompt")
        checks = item.get("checks", {})
        if not isinstance(case_id, str) or not case_id.strip():
            raise DataError(f"Record {index}: id must be a non-empty string")
        if case_id in seen:
            raise DataError(f"Duplicate test case id: {case_id}")
        if not isinstance(prompt, str):
            raise DataError(f"Case {case_id!r}: prompt must be a string")
        if not isinstance(checks, dict):
            raise DataError(f"Case {case_id!r}: checks must be an object")

        for field in ("must_contain", "must_not_contain", "matches_regex", "must_not_match_regex"):
            if field in checks:
                values = _string_list(checks[field], field, case_id)
                if field.endswith("regex"):
                    for pattern in values:
                        try:
                            re.compile(pattern)
                        except re.error as exc:
                            raise DataError(
                                f"Case {case_id!r}: invalid regex {pattern!r}: {exc}"
                            ) from exc

        for field in ("min_chars", "max_chars"):
            if field in checks:
                value = checks[field]
                if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                    raise DataError(f"Case {case_id!r}: {field} must be a non-negative integer")
        if "min_chars" in checks and "max_chars" in checks:
            if checks["min_chars"] > checks["max_chars"]:
                raise DataError(f"Case {case_id!r}: min_chars cannot exceed max_chars")

        seen.add(case_id)
        cases.append(TestCase(case_id, prompt, checks))
    return cases


def load_outputs(path: str | Path) -> dict[str, str]:
    """Load model outputs from JSONL records containing id and output."""
    outputs: dict[str, str] = {}
    for index, item in enumerate(_read_jsonl(path), start=1):
        output_id = item.get("id")
        output = item.get("output")
        if not isinstance(output_id, str) or not output_id.strip():
            raise DataError(f"Output record {index}: id must be a non-empty string")
        if output_id in outputs:
            raise DataError(f"Duplicate output id: {output_id}")
        if not isinstance(output, str):
            raise DataError(f"Output {output_id!r}: output must be a string")
        outputs[output_id] = output
    return outputs


def evaluate(case: TestCase, output: str | None) -> EvaluationResult:
    """Run deterministic checks for one case."""
    failures: list[str] = []
    if output is None:
        return EvaluationResult(case.id, False, ("Missing output",), None)

    checks = case.checks
    lowered = output.casefold()

    for phrase in checks.get("must_contain", []):
        if phrase.casefold() not in lowered:
            failures.append(f"Missing required phrase: {phrase!r}")
    for phrase in checks.get("must_not_contain", []):
        if phrase.casefold() in lowered:
            failures.append(f"Found forbidden phrase: {phrase!r}")
    for pattern in checks.get("matches_regex", []):
        if re.search(pattern, output) is None:
            failures.append(f"Output did not match regex: {pattern!r}")
    for pattern in checks.get("must_not_match_regex", []):
        if re.search(pattern, output) is not None:
            failures.append(f"Output matched forbidden regex: {pattern!r}")

    length = len(output)
    if "min_chars" in checks and length < checks["min_chars"]:
        failures.append(f"Output too short: {length} characters (minimum {checks['min_chars']})")
    if "max_chars" in checks and length > checks["max_chars"]:
        failures.append(f"Output too long: {length} characters (maximum {checks['max_chars']})")

    return EvaluationResult(case.id, not failures, tuple(failures), output)


def evaluate_all(cases: Iterable[TestCase], outputs: dict[str, str]) -> list[EvaluationResult]:
    """Evaluate all cases; outputs with unknown IDs are ignored."""
    return [evaluate(case, outputs.get(case.id)) for case in cases]
