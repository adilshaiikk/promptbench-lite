"""Import test cases from PromptBench JSON, JSONL, and CSV datasets."""
from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from typing import Any

from .core import DataError, extract_case_records


def _phrases(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, (list, tuple)):
        return ", ".join(str(item).strip() for item in value if str(item).strip())
    raise ValueError("Phrase checks must be text or a list of text values.")


def _minimum(value: Any) -> Any:
    if value is None or value == "":
        return None
    try:
        parsed = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("Minimum characters must be a non-negative whole number.") from exc
    if parsed < 0 or str(value).strip() not in {str(parsed), f"{parsed}.0"}:
        raise ValueError("Minimum characters must be a non-negative whole number.")
    return parsed


def _non_empty_text(value: Any) -> str:
    if value is None or isinstance(value, bool):
        return ""
    return str(value).strip()


def _case_row(item: Any, index: int) -> dict[str, Any]:
    if not isinstance(item, dict):
        raise ValueError(f"Test case {index} must be a JSON object.")
    checks = item.get("checks") or {}
    if not isinstance(checks, dict):
        raise ValueError(f"Checks for test case {index} must be a JSON object.")
    case_id = _non_empty_text(item.get("id")) or _non_empty_text(item.get("test_id"))
    prompt = _non_empty_text(item.get("prompt")) or _non_empty_text(item.get("input"))
    if not case_id or not prompt:
        raise ValueError(f"Test case {index} needs both an id and a prompt.")
    required = item.get(
        "required phrases",
        item.get("required_phrases", item.get("required", item.get("must_contain", checks.get("must_contain", [])))),
    )
    forbidden = item.get(
        "forbidden phrases",
        item.get("forbidden_phrases", item.get("forbidden", item.get("must_not_contain", checks.get("must_not_contain", [])))),
    )
    minimum = item.get(
        "minimum characters",
        item.get(
            "minimum_characters",
            item.get("min_chars", item.get("minChars", checks.get("min_chars"))),
        ),
    )
    if minimum == 0 and "min_chars" not in checks and item.get("minChars") == 0:
        minimum = None
    return {
        "id": case_id,
        "prompt": prompt,
        "required phrases": _phrases(required),
        "forbidden phrases": _phrases(forbidden),
        "minimum characters": _minimum(minimum),
    }


def parse_case_upload(content: bytes, filename: str) -> list[dict[str, Any]]:
    """Parse and normalize a JSON array, promptbench-lite/v1 JSON, JSONL, or CSV into editor rows."""
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("The dataset must be a UTF-8 text file.") from exc
    suffix = Path(filename).suffix.lower()
    if suffix == ".json":
        try:
            payload = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON dataset: {exc.msg}.") from exc
        try:
            items = extract_case_records(payload)
        except DataError as exc:
            raise ValueError(str(exc)) from exc
    elif suffix == ".jsonl":
        items = []
        for line_number, line in enumerate(text.splitlines(), 1):
            if not line.strip():
                continue
            try:
                items.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON on line {line_number}: {exc.msg}.") from exc
    elif suffix == ".csv":
        try:
            items = list(csv.DictReader(io.StringIO(text)))
        except csv.Error as exc:
            raise ValueError(f"Invalid CSV dataset: {exc}.") from exc
        if not items:
            raise ValueError("CSV dataset has no case rows.")
    else:
        raise ValueError("Use a .json, .jsonl, or .csv dataset.")
    if not items:
        raise ValueError("Dataset has no test cases.")
    rows = [_case_row(item, index) for index, item in enumerate(items, 1)]
    ids = [row["id"] for row in rows]
    if len(set(ids)) != len(ids):
        raise ValueError("Every test case ID in the dataset must be unique.")
    return rows


def parse_output_upload(content: bytes, filename: str) -> list[dict[str, str]]:
    """Parse JSON, JSONL, or CSV model outputs into response-editor rows."""
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("The output file must be UTF-8 text.") from exc
    suffix = Path(filename).suffix.lower()
    if suffix == ".json":
        try:
            payload = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON output file: {exc.msg}.") from exc
        if isinstance(payload, dict) and isinstance(payload.get("outputs"), list):
            items = payload["outputs"]
        elif isinstance(payload, list):
            items = payload
        elif isinstance(payload, dict) and all(isinstance(value, str) for value in payload.values()):
            items = [{"id": case_id, "output": output} for case_id, output in payload.items()]
        else:
            raise ValueError("JSON outputs must be an array, an object with an 'outputs' array, or an ID-to-output object.")
    elif suffix == ".jsonl":
        items = []
        for line_number, line in enumerate(text.splitlines(), 1):
            if not line.strip():
                continue
            try:
                items.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON on line {line_number}: {exc.msg}.") from exc
    elif suffix == ".csv":
        try:
            items = list(csv.DictReader(io.StringIO(text)))
        except csv.Error as exc:
            raise ValueError(f"Invalid CSV output file: {exc}.") from exc
        if not items:
            raise ValueError("CSV output file has no response rows.")
    else:
        raise ValueError("Use a .json, .jsonl, or .csv output file.")
    if not items:
        raise ValueError("Output file has no responses.")
    rows = []
    for index, item in enumerate(items, 1):
        if not isinstance(item, dict):
            raise ValueError(f"Response {index} must be a JSON object.")
        case_id = _non_empty_text(item.get("id"))
        if not case_id:
            raise ValueError(f"Response {index} needs an id.")
        if "output" not in item and "response" not in item:
            raise ValueError(f"Response {index} needs an output field.")
        output = item.get("output", item.get("response"))
        if output is None:
            output = ""
        elif not isinstance(output, str):
            raise ValueError(f"Output for {case_id!r} must be text.")
        rows.append({"id": case_id, "output": output})
    ids = [row["id"] for row in rows]
    if len(set(ids)) != len(ids):
        raise ValueError("Every response ID in the file must be unique.")
    return rows


def assess_output_coverage(expected_ids: list[str], output_ids: list[str]) -> dict[str, Any]:
    """Report missing and unknown response IDs without hiding partial evaluations."""
    expected = {str(case_id).strip() for case_id in expected_ids if str(case_id).strip()}
    actual = {str(output_id).strip() for output_id in output_ids if str(output_id).strip()}
    return {
        "expected": len(expected),
        "matched": len(expected & actual),
        "missing": sorted(expected - actual),
        "unexpected": sorted(actual - expected),
    }


def output_coverage_messages(coverage: dict[str, Any]) -> list[str]:
    """Create concise UI messages for incomplete or extra response IDs."""
    messages = []
    if coverage.get("missing"):
        messages.append(
            f'Missing responses for test IDs: {", ".join(coverage["missing"])}. These cases count as failed.'
        )
    if coverage.get("unexpected"):
        messages.append(f'Unused response IDs: {", ".join(coverage["unexpected"])}.')
    return messages
