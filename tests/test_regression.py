import json

import pytest

from promptbench.cli import main as cli_main
from promptbench.core import DataError, EvaluationResult
from promptbench.regression import (
    RegressionThresholds,
    evaluate_regression,
    load_results_from_report,
)


def test_thresholds_validate_inputs():
    with pytest.raises(ValueError, match="min_pass_rate"):
        RegressionThresholds(min_pass_rate=1.2)
    with pytest.raises(ValueError, match="max_pass_rate_drop"):
        RegressionThresholds(max_pass_rate_drop=-0.1)
    with pytest.raises(ValueError, match="max_new_failures"):
        RegressionThresholds(max_new_failures=-1)
    with pytest.raises(ValueError, match="max_new_failures"):
        RegressionThresholds(max_new_failures=True)  # type: ignore[arg-type]


def test_evaluate_regression_passes_and_detects_violations():
    baseline = [
        EvaluationResult("a", True, (), "ok"),
        EvaluationResult("b", True, (), "ok"),
        EvaluationResult("c", False, ("err",), "bad"),
    ]
    improved_candidate = [
        EvaluationResult("a", True, (), "ok"),
        EvaluationResult("b", True, (), "ok"),
        EvaluationResult("c", True, (), "ok"),
    ]
    report_ok = evaluate_regression(baseline, improved_candidate, RegressionThresholds(min_pass_rate=0.9))
    assert report_ok.passed is True
    assert report_ok.recovered_cases == ("c",)
    assert report_ok.regressed_cases == ()
    assert report_ok.violations == ()

    regressed_candidate = [
        EvaluationResult("a", False, ("missing",), "bad"),
        EvaluationResult("b", True, (), "ok"),
        EvaluationResult("c", True, (), "ok"),
    ]
    # Overall pass rate is still 2/3, so drop is 0, but case 'a' regressed from pass -> fail!
    report_fail = evaluate_regression(
        baseline,
        regressed_candidate,
        RegressionThresholds(min_pass_rate=0.8, max_pass_rate_drop=0.0, max_new_failures=0),
    )
    assert report_fail.passed is False
    assert report_fail.regressed_cases == ("a",)
    assert report_fail.recovered_cases == ("c",)
    assert len(report_fail.violations) == 2
    assert any("below minimum threshold" in v for v in report_fail.violations)
    assert any("pass-to-fail regression" in v for v in report_fail.violations)


def test_evaluate_regression_detects_pass_rate_drop_and_min_score():
    baseline = [EvaluationResult("a", True, (), "ok"), EvaluationResult("b", True, (), "ok")]
    candidate = [EvaluationResult("a", True, (), "ok"), EvaluationResult("b", False, ("err",), "bad")]

    report = evaluate_regression(
        baseline,
        candidate,
        RegressionThresholds(max_pass_rate_drop=0.1, max_new_failures=1, min_score=0.8),
        candidate_score=0.65,
    )
    assert report.passed is False
    assert report.pass_rate_delta == -0.5
    assert any("dropped by 0.5000" in v for v in report.violations)
    assert any("Candidate score 0.6500" in v for v in report.violations)

    with pytest.raises(ValueError, match="candidate_score"):
        evaluate_regression(
            baseline,
            candidate,
            RegressionThresholds(min_score=0.8),
            candidate_score=float("nan"),
        )


def test_load_results_from_report_validates_schema(tmp_path):
    report_path = tmp_path / "report.json"
    report_path.write_text(
        json.dumps({"results": [{"id": "a", "passed": True, "failures": [], "output": "ok"}]}),
        encoding="utf-8",
    )
    loaded = load_results_from_report(report_path)
    assert loaded == [EvaluationResult("a", True, (), "ok")]

    bad_path = tmp_path / "bad.json"
    bad_path.write_text('{"results":[{"id":"a","passed":"yes"}]}', encoding="utf-8")
    with pytest.raises(DataError, match="boolean"):
        load_results_from_report(bad_path)


def test_cli_regress_and_compare_gate_exit_codes(tmp_path, capsys):
    cases = tmp_path / "cases.jsonl"
    cases.write_text(
        '{"id":"a","prompt":"Say hi","checks":{"must_contain":["hi"]}}\n'
        '{"id":"b","prompt":"Say bye","checks":{"must_contain":["bye"]}}\n',
        encoding="utf-8",
    )
    baseline = tmp_path / "base.jsonl"
    baseline.write_text('{"id":"a","output":"hi"}\n{"id":"b","output":"bye"}\n', encoding="utf-8")
    candidate_bad = tmp_path / "cand_bad.jsonl"
    candidate_bad.write_text('{"id":"a","output":"hi"}\n{"id":"b","output":"nope"}\n', encoding="utf-8")
    report_out = tmp_path / "reg.json"

    fail_code = cli_main([
        "regress",
        str(cases),
        str(baseline),
        str(candidate_bad),
        "--min-pass-rate",
        "0.9",
        "--max-drop",
        "0.0",
        "--max-new-failures",
        "0",
        "--report",
        str(report_out),
    ])
    assert fail_code == 1
    reg_payload = json.loads(report_out.read_text(encoding="utf-8"))
    assert reg_payload["passed"] is False
    assert reg_payload["regressed_cases"] == ["b"]

    pass_code = cli_main(["regress", str(cases), str(baseline), str(baseline)])
    assert pass_code == 0

    compare_fail = cli_main([
        "compare",
        str(cases),
        str(baseline),
        str(candidate_bad),
        "--fail-on-regression",
    ])
    assert compare_fail == 1
