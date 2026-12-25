"""Core loading, evaluation, comparison, and report helpers."""

from __future__ import annotations

import csv
import html
import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable, Iterable

_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


class DataError(ValueError):
    """Raised when input data is invalid."""


@dataclass(frozen=True)
class TestCase:
    id: str
    prompt: str
    checks: dict[str, Any]
    tags: tuple[str, ...] = ()


@dataclass(frozen=True)
class EvaluationResult:
    id: str
    passed: bool
    failures: tuple[str, ...]
    output: str | None

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["failures"] = list(self.failures)
        return result


@dataclass(frozen=True)
class ComparisonResult:
    id: str
    baseline_passed: bool
    candidate_passed: bool
    winner: str
    baseline_failures: tuple[str, ...]
    candidate_failures: tuple[str, ...]


def sanitize_csv_cell(value: Any) -> str:
    """Prefix leading spreadsheet formula trigger characters to prevent CSV injection."""
    text = "" if value is None else str(value)
    if text.startswith(_CSV_FORMULA_PREFIXES):
        return "'" + text
    return text


def _read_jsonl(path: str | Path) -> list[dict[str, Any]]:
    records = []
    source = Path(path)
    try:
        lines = source.read_text(encoding="utf-8-sig").splitlines()
    except OSError as exc:
        raise DataError(f"Cannot read {source}: {exc}") from exc
    for line_number, raw in enumerate(lines, 1):
        if not raw.strip():
            continue
        try:
            item = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise DataError(f"{source}:{line_number}: invalid JSON: {exc.msg}") from exc
        if not isinstance(item, dict):
            raise DataError(f"{source}:{line_number}: each JSONL record must be an object")
        records.append(item)
    return records


def _interpolate_vars(template: str, variables: dict[str, Any]) -> str:
    if not variables:
        return template
    return re.sub(
        r"\{\{(\w+)\}\}",
        lambda match: str(variables[match.group(1)]) if match.group(1) in variables else match.group(0),
        template,
    )


def extract_case_records(payload: Any) -> list[dict[str, Any]]:
    """Extract raw case dictionaries from JSON arrays, wrapper objects, or promptbench-lite/v1 payloads."""
    if isinstance(payload, list):
        return payload
    if not isinstance(payload, dict):
        raise DataError("JSON dataset must be an array of cases or an object with a 'cases' array.")

    if isinstance(payload.get("cases"), list):
        return payload["cases"]
    if isinstance(payload.get("test_cases"), list):
        return payload["test_cases"]

    if payload.get("format") == "promptbench-lite/v1":
        raw_vars = payload.get("variables", {})
        if isinstance(raw_vars, str) and raw_vars.strip():
            try:
                raw_vars = json.loads(raw_vars)
            except json.JSONDecodeError:
                raw_vars = {}
        variables = raw_vars if isinstance(raw_vars, dict) else {}
        legacy_cases = []
        for variant_id, key in (("variant-a", "promptA"), ("variant-b", "promptB")):
            raw_prompt = payload.get(key)
            if isinstance(raw_prompt, str) and raw_prompt.strip():
                legacy_cases.append(
                    {
                        "id": variant_id,
                        "prompt": _interpolate_vars(raw_prompt, variables),
                        "checks": {},
                        "tags": ["promptbench", variant_id],
                    }
                )
        if legacy_cases:
            return legacy_cases
        raise DataError("Dataset has no test cases.")

    if "id" in payload and "prompt" in payload:
        return [payload]

    raise DataError("JSON dataset must be an array of cases or an object with a 'cases' array.")


def _string_list(value: Any, field: str, case_id: str) -> list[str]:
    if not isinstance(value, list) or any(not isinstance(x, str) for x in value):
        raise DataError(f"Case {case_id!r}: {field} must be a list of strings")
    return value


def _normalize_checks(item: dict[str, Any], case_id: str) -> dict[str, Any]:
    raw_checks = item.get("checks")
    if raw_checks is None:
        checks: dict[str, Any] = {}
    elif isinstance(raw_checks, dict):
        checks = dict(raw_checks)
    else:
        raise DataError(f"Case {case_id!r}: checks must be an object")

    aliases = (
        ("must_contain", ("required", "must_contain")),
        ("must_not_contain", ("forbidden", "must_not_contain")),
        ("matches_regex", ("regex", "matches_regex")),
        ("must_not_match_regex", ("forbiddenRegex", "must_not_match_regex")),
    )
    for canonical, keys in aliases:
        if canonical not in checks:
            for key in keys:
                if key in item and item[key] is not None:
                    checks[canonical] = item[key]
                    break

    for canonical, keys in (("min_chars", ("minChars", "min_chars")), ("max_chars", ("maxChars", "max_chars"))):
        if canonical not in checks:
            for key in keys:
                if key in item and item[key] is not None:
                    if isinstance(item[key], bool):
                        raise DataError(f"Case {case_id!r}: {key} must be an integer, not a boolean")
                    if item[key] != 0:
                        checks[canonical] = item[key]
                    break
        elif isinstance(checks[canonical], bool):
            raise DataError(f"Case {case_id!r}: {canonical} must be an integer, not a boolean")
    return checks


def load_cases(path: str | Path) -> list[TestCase]:
    source = Path(path)
    if source.suffix.lower() == ".json":
        try:
            text = source.read_text(encoding="utf-8-sig")
        except OSError as exc:
            raise DataError(f"Cannot read {source}: {exc}") from exc
        try:
            payload = json.loads(text)
        except json.JSONDecodeError as exc:
            raise DataError(f"{source}: invalid JSON: {exc.msg}") from exc
        raw_records = extract_case_records(payload)
    else:
        raw_records = _read_jsonl(source)

    cases, seen = [], set()
    for index, item in enumerate(raw_records, 1):
        if not isinstance(item, dict):
            raise DataError(f"Record {index}: each test case must be an object")
        case_id, prompt = item.get("id"), item.get("prompt")
        if not isinstance(case_id, str) or not case_id.strip():
            raise DataError(f"Record {index}: id must be a non-empty string")
        if case_id in seen:
            raise DataError(f"Duplicate test case id: {case_id}")
        if not isinstance(prompt, str):
            raise DataError(f"Case {case_id!r}: prompt must be a string")

        checks = _normalize_checks(item, case_id)
        tags = item.get("tags")
        if tags is None and isinstance(item.get("tag"), str) and item["tag"].strip():
            tags = [item["tag"].strip()]
        elif tags is None:
            tags = []
        tags = _string_list(tags, "tags", case_id)

        for field in ("must_contain", "must_not_contain", "matches_regex", "must_not_match_regex"):
            if field in checks:
                values = _string_list(checks[field], field, case_id)
                if field.endswith("regex"):
                    for pattern in values:
                        try:
                            re.compile(pattern)
                        except re.error as exc:
                            raise DataError(f"Case {case_id!r}: invalid regex {pattern!r}: {exc}") from exc
        for field in ("min_chars", "max_chars"):
            if field in checks:
                value = checks[field]
                if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                    raise DataError(f"Case {case_id!r}: {field} must be a non-negative integer")
        if "min_chars" in checks and "max_chars" in checks and checks["min_chars"] > checks["max_chars"]:
            raise DataError(f"Case {case_id!r}: min_chars cannot exceed max_chars")
        seen.add(case_id)
        cases.append(TestCase(case_id, prompt, checks, tuple(tags)))
    if not cases:
        raise DataError(f"{source}: no test cases found")
    return cases


def load_outputs(path: str | Path) -> dict[str, str]:
    outputs = {}
    for index, item in enumerate(_read_jsonl(path), 1):
        output_id, output = item.get("id"), item.get("output")
        if not isinstance(output_id, str) or not output_id.strip():
            raise DataError(f"Output record {index}: id must be a non-empty string")
        if output_id in outputs:
            raise DataError(f"Duplicate output id: {output_id}")
        if not isinstance(output, str):
            raise DataError(f"Output {output_id!r}: output must be a string")
        outputs[output_id] = output
    return outputs


def evaluate(case: TestCase, output: str | None) -> EvaluationResult:
    failures = []
    if output is None:
        return EvaluationResult(case.id, False, ("Missing output",), None)
    checks, lowered = case.checks, output.casefold()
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
    return [evaluate(case, outputs.get(case.id)) for case in cases]


def compare_results(baseline: Iterable[EvaluationResult], candidate: Iterable[EvaluationResult]) -> list[ComparisonResult]:
    """Compare pass/fail outcomes. Ties mean both pass or both fail."""
    left: dict[str, EvaluationResult] = {}
    for r in baseline:
        if r.id in left:
            raise DataError(f"Duplicate baseline result id: {r.id}")
        left[r.id] = r
    right: dict[str, EvaluationResult] = {}
    for r in candidate:
        if r.id in right:
            raise DataError(f"Duplicate candidate result id: {r.id}")
        right[r.id] = r
    if left.keys() != right.keys():
        raise DataError("Baseline and candidate must contain the same test case IDs")
    rows = []
    for case_id in left:
        a, b = left[case_id], right[case_id]
        winner = "candidate" if b.passed and not a.passed else "baseline" if a.passed and not b.passed else "tie"
        rows.append(ComparisonResult(case_id, a.passed, b.passed, winner, a.failures, b.failures))
    return rows


def summarize(results: Iterable[EvaluationResult]) -> dict[str, int | float]:
    items = list(results)
    total = len(items)
    passed = sum(item.passed for item in items)
    return {
        "total": total,
        "passed": passed,
        "failed": total - passed,
        "pass_rate": round(passed / total, 4) if total else 0.0,
    }


def write_csv_report(results: Iterable[EvaluationResult], path: str | Path) -> None:
    with Path(path).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["id", "passed", "failures", "output"])
        writer.writeheader()
        for result in results:
            writer.writerow({
                "id": sanitize_csv_cell(result.id),
                "passed": result.passed,
                "failures": sanitize_csv_cell(" | ".join(result.failures)),
                "output": sanitize_csv_cell(result.output or ""),
            })


def write_html_report(results: Iterable[EvaluationResult], path: str | Path, title: str = "PromptBench Lite report") -> None:
    items = list(results)
    rows = []
    for item in items:
        status = "PASS" if item.passed else "FAIL"
        failures = "<br>".join(html.escape(x) for x in item.failures) or "—"
        rows.append(f"<tr><td>{html.escape(item.id)}</td><td class='{status.lower()}'>{status}</td><td>{failures}</td><td><pre>{html.escape(item.output or '')}</pre></td></tr>")
    summary = summarize(items)
    document = f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>{html.escape(title)}</title>
<style>body{{font:15px system-ui,sans-serif;margin:2rem;color:#222}}table{{border-collapse:collapse;width:100%}}th,td{{border:1px solid #ddd;padding:.65rem;text-align:left;vertical-align:top}}pre{{white-space:pre-wrap;max-width:32rem}}.pass{{color:#18733b}}.fail{{color:#b42318}}</style>
<h1>{html.escape(title)}</h1><p>{summary['passed']} / {summary['total']} passed ({summary['pass_rate']:.1%})</p>
<table><thead><tr><th>Case</th><th>Status</th><th>Failures</th><th>Output</th></tr></thead><tbody>{''.join(rows)}</tbody></table></html>"""
    Path(path).write_text(document, encoding="utf-8")


def rubric_score(output: str, rubric: str, scorer: Callable[[str, str], float]) -> float:
    """Run a user-supplied semantic scorer; no model or network is called here."""
    score = scorer(output, rubric)
    if isinstance(score, bool) or not isinstance(score, (int, float)) or not 0 <= score <= 1:
        raise ValueError("scorer must return a numeric score between 0 and 1")
    return float(score)
