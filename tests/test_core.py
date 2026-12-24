import json

import pytest

from promptbench.core import (
    DataError, EvaluationResult, TestCase, compare_results, evaluate, evaluate_all,
    load_cases, load_outputs, rubric_score, sanitize_csv_cell, summarize, write_csv_report, write_html_report,
)


def test_phrase_regex_and_length_checks():
    case = TestCase("a", "prompt", {"must_contain": ["hello"], "must_not_contain": ["secret"],
        "matches_regex": [r"order #[0-9]+"], "must_not_match_regex": [r"password\s*="],
        "min_chars": 5, "max_chars": 100})
    assert evaluate(case, "Hello order #123").passed
    assert not evaluate(case, "hello order #123 password=bad").passed


def test_missing_output_fails():
    assert evaluate(TestCase("x", "p", {}), None).failures == ("Missing output",)


def test_loaders_reject_duplicate_ids_and_invalid_regex(tmp_path):
    path = tmp_path / "cases.jsonl"
    path.write_text('{"id":"a","prompt":"x"}\n{"id":"a","prompt":"y"}\n', encoding="utf-8")
    with pytest.raises(DataError, match="Duplicate"):
        load_cases(path)
    path.write_text('{"id":"b","prompt":"x","checks":{"matches_regex":["["]}}\n', encoding="utf-8")
    with pytest.raises(DataError, match="invalid regex"):
        load_cases(path)


def test_tags_are_loaded_and_filterable(tmp_path):
    path = tmp_path / "cases.jsonl"
    path.write_text(json.dumps({"id":"a","prompt":"x","tags":["safety"]}) + "\n", encoding="utf-8")
    assert load_cases(path)[0].tags == ("safety",)


def test_compare_results_identifies_winner_and_tie():
    baseline = [EvaluationResult("a", False, ("bad",), "x"), EvaluationResult("b", True, (), "ok")]
    candidate = [EvaluationResult("a", True, (), "ok"), EvaluationResult("b", True, (), "ok")]
    rows = compare_results(baseline, candidate)
    assert [row.winner for row in rows] == ["candidate", "tie"]


def test_compare_requires_matching_case_ids():
    with pytest.raises(DataError, match="same test case IDs"):
        compare_results([EvaluationResult("a", True, (), "")], [])


def test_summary_csv_and_html_reports(tmp_path):
    results = [EvaluationResult("a", True, (), "<safe>"), EvaluationResult("b", False, ("missing",), "")]
    assert summarize(results)["pass_rate"] == 0.5
    csv_path, html_path = tmp_path / "report.csv", tmp_path / "report.html"
    write_csv_report(results, csv_path)
    write_html_report(results, html_path)
    assert "id,passed" in csv_path.read_text(encoding="utf-8")
    assert "&lt;safe&gt;" in html_path.read_text(encoding="utf-8")


def test_rubric_hook_validates_score():
    assert rubric_score("answer", "be accurate", lambda output, rubric: 0.8) == 0.8
    with pytest.raises(ValueError):
        rubric_score("answer", "rubric", lambda output, rubric: 2)


def test_output_loader(tmp_path):
    path = tmp_path / "out.jsonl"
    path.write_text('{"id":"a","output":"hello"}\n', encoding="utf-8")
    assert load_outputs(path) == {"a": "hello"}


def test_csv_formula_sanitization(tmp_path):
    for prefix in ("=", "+", "-", "@", "\t", "\r"):
        assert sanitize_csv_cell(f"{prefix}SUM(1,2)") == f"'{prefix}SUM(1,2)"
    assert sanitize_csv_cell("normal text") == "normal text"

    results = [
        EvaluationResult("=id1", False, ("+bad",), "@cmd|' /C calc'!A0"),
        EvaluationResult("-id2", False, ("\tformula",), "\rpayload"),
    ]
    csv_path = tmp_path / "safe.csv"
    write_csv_report(results, csv_path)
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        content = handle.read()
    assert "'=id1" in content
    assert "'+bad" in content
    assert "'@cmd" in content
    assert "'-id2" in content
    assert "'\tformula" in content
    assert "'\rpayload" in content


def test_load_cases_supports_promptbench_lite_v1_json_and_legacy(tmp_path):
    v1_path = tmp_path / "export.json"
    v1_payload = {
        "format": "promptbench-lite/v1",
        "version": 1,
        "exportedAt": "2026-12-24T00:00:00.000Z",
        "variables": {"product": "Aether"},
        "cases": [
            {
                "id": "variant-a",
                "prompt": "Pitch Aether in 2 sentences.",
                "checks": {"must_contain": ["Aether"], "min_chars": 10},
                "tags": ["promptbench", "variant-a"],
            }
        ],
    }
    v1_path.write_text(json.dumps(v1_payload), encoding="utf-8")
    cases = load_cases(v1_path)
    assert len(cases) == 1
    assert cases[0].id == "variant-a"
    assert cases[0].checks["must_contain"] == ["Aether"]
    assert cases[0].tags == ("promptbench", "variant-a")

    legacy_path = tmp_path / "legacy.json"
    legacy_path.write_text(
        json.dumps({
            "format": "promptbench-lite/v1",
            "promptA": "Pitch {{product}}",
            "promptB": "",
            "variables": '{"product":"Aether"}',
        }),
        encoding="utf-8",
    )
    legacy_cases = load_cases(legacy_path)
    assert len(legacy_cases) == 1
    assert legacy_cases[0].id == "variant-a"
    assert legacy_cases[0].prompt == "Pitch Aether"
