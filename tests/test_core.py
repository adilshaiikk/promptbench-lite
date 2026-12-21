import json

import pytest

from promptbench.core import DataError, TestCase, evaluate, evaluate_all, load_cases, load_outputs


def test_required_and_forbidden_phrases():
    case = TestCase("a", "prompt", {"must_contain": ["hello"], "must_not_contain": ["secret"]})
    assert evaluate(case, "Hello there").passed
    result = evaluate(case, "hello secret")
    assert not result.passed
    assert "Found forbidden phrase: 'secret'" in result.failures


def test_length_checks():
    case = TestCase("a", "prompt", {"min_chars": 3, "max_chars": 5})
    assert evaluate(case, "four").passed
    assert not evaluate(case, "no").passed
    assert not evaluate(case, "too long").passed


def test_regex_checks():
    case = TestCase("a", "prompt", {"matches_regex": [r"order #[0-9]+"], "must_not_match_regex": [r"password\s*="]})
    assert evaluate(case, "Your order #123 is ready").passed
    assert not evaluate(case, "order #123; password=abc").passed


def test_missing_output_fails():
    result = evaluate(TestCase("missing", "prompt", {}), None)
    assert not result.passed
    assert result.failures == ("Missing output",)


def test_loaders_and_duplicate_ids(tmp_path):
    cases_path = tmp_path / "cases.jsonl"
    outputs_path = tmp_path / "outputs.jsonl"
    cases_path.write_text(json.dumps({"id": "a", "prompt": "Hi", "checks": {}}) + "\n", encoding="utf-8")
    outputs_path.write_text(json.dumps({"id": "a", "output": "Hello"}) + "\n", encoding="utf-8")
    assert load_cases(cases_path)[0].id == "a"
    assert load_outputs(outputs_path) == {"a": "Hello"}
    cases_path.write_text(
        '{"id":"a","prompt":"x"}\n{"id":"a","prompt":"y"}\n', encoding="utf-8"
    )
    with pytest.raises(DataError, match="Duplicate"):
        load_cases(cases_path)


def test_invalid_regex_rejected(tmp_path):
    path = tmp_path / "cases.jsonl"
    path.write_text('{"id":"a","prompt":"x","checks":{"matches_regex":["["]}}\n', encoding="utf-8")
    with pytest.raises(DataError, match="invalid regex"):
        load_cases(path)


def test_invalid_check_types_rejected(tmp_path):
    path = tmp_path / "cases.jsonl"
    path.write_text('{"id":"a","prompt":"x","checks":{"min_chars":true}}\n', encoding="utf-8")
    with pytest.raises(DataError, match="non-negative integer"):
        load_cases(path)


def test_evaluate_all_reports_each_case():
    cases = [TestCase("a", "x", {}), TestCase("b", "y", {})]
    results = evaluate_all(cases, {"a": "ok"})
    assert [result.passed for result in results] == [True, False]
