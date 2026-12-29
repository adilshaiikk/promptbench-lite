from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from promptbench.core import EvaluationResult, TestCase
from promptbench.workspace import WorkspaceStore


@pytest.fixture(autouse=True)
def _isolate_workspace_db(monkeypatch, tmp_path):
    monkeypatch.setenv("PROMPTBENCH_DB_PATH", str(tmp_path / "workspace.sqlite3"))


def test_web_app_renders_and_builtin_failure_test_passes():
    app_path = Path(__file__).resolve().parents[1] / "web_app.py"
    app = AppTest.from_file(str(app_path)).run(timeout=15)

    assert not app.exception
    assert any("PromptBench Lite" in title.value for title in app.title)
    assert any(item.label == "Choose model outputs" for item in app.get("file_uploader"))
    download_labels = {button.label for button in app.get("download_button")}
    assert "Download CSV template" in download_labels
    assert "Export test set as JSON" in download_labels
    assert "Export test set as CSV" in download_labels

    self_test = next(button for button in app.button if button.label == "Run built-in failure-detection test")
    self_test.click().run(timeout=15)

    assert not app.exception
    assert any("Self-test passed" in item.value for item in app.success)


def test_saved_run_details_are_available_in_workspace(monkeypatch, tmp_path):
    monkeypatch.setenv("PROMPTBENCH_DB_PATH", str(tmp_path / "workspace.sqlite3"))
    store = WorkspaceStore()
    project = store.create_workspace("History test")
    store.save_cases(project["id"], [TestCase("case-1", "Test prompt", {}, ())])
    store.save_run(
        project["id"],
        "Baseline",
        [EvaluationResult("case-1", True, (), "Saved response")],
        {"total": 1, "passed": 1, "failed": 0, "pass_rate": 1.0},
    )

    app_path = Path(__file__).resolve().parents[1] / "web_app.py"
    app = AppTest.from_file(str(app_path)).run(timeout=15)

    assert not app.exception
    assert any(item.label == "Open saved evaluation" for item in app.selectbox)
    assert any(item.label == "Download saved run report" for item in app.get("download_button"))

    assert any("Pass rate across saved evaluations" in item.value for item in app.caption)


def test_prompt_version_comparison_renders_visualization():
    app_path = Path(__file__).resolve().parents[1] / "web_app.py"
    app = AppTest.from_file(str(app_path)).run(timeout=15)
    compare = next(button for button in app.button if button.label == "Compare prompt versions")
    compare.click().run()

    assert not app.exception
    assert any(metric.label == "Baseline pass rate" for metric in app.metric)
    assert any(metric.label == "Candidate pass rate" for metric in app.metric)


def test_manual_evaluation_outcome_chart_renders():
    app_path = Path(__file__).resolve().parents[1] / "web_app.py"
    app = AppTest.from_file(str(app_path)).run(timeout=15)
    run_evaluation = next(button for button in app.button if button.label == "Run evaluation")
    run_evaluation.click().run()

    assert not app.exception
    assert any(metric.label == "Pass rate" for metric in app.metric)
    assert any(item.value == "Case outcomes" for item in app.caption)
    assert any(button.label == "Download HTML report" for button in app.get("download_button"))

    search = next(item for item in app.text_input if item.label == "Search test ID")
    search.set_value("format-001").run()
    assert any(item.value == "Showing 1 of 2 cases." for item in app.caption)

    status = next(item for item in app.selectbox if item.label == "Case status")
    status.set_value("Failed only").run()
    assert any(item.value == "Showing 0 of 2 cases." for item in app.caption)


def test_manual_and_live_evaluations_save_named_runs(monkeypatch, tmp_path):
    monkeypatch.setenv("PROMPTBENCH_DB_PATH", str(tmp_path / "workspace.sqlite3"))
    store = WorkspaceStore()
    project = store.create_workspace("Saved evaluations")

    app_path = Path(__file__).resolve().parents[1] / "web_app.py"
    app = AppTest.from_file(str(app_path)).run(timeout=15)
    run_evaluation = next(button for button in app.button if button.label == "Run evaluation")
    run_evaluation.click().run()
    assert not app.exception

    manual_name = next(item for item in app.text_input if item.label == "Evaluation name")
    manual_name.set_value("Candidate prompt").run()
    save_manual = next(button for button in app.button if button.label == "Save this evaluation to project history")
    save_manual.click().run()
    assert not app.exception

    app.session_state["live_results"] = [EvaluationResult("case-1", True, (), "Live response")]
    app.session_state["live_summary"] = {"total": 1, "passed": 1, "failed": 0, "pass_rate": 1.0}
    app.session_state["live_records"] = [{"id": "case-1", "output": "Live response"}]
    app.session_state["live_provider_label"] = "openai · gpt-test"
    app.run()

    live_name = next(item for item in app.text_input if item.label == "Evaluation name" and item.key == "live_run_name")
    live_name.set_value("Provider baseline").run()
    save_live = next(button for button in app.button if button.label == "Save live evaluation to project history")
    save_live.click().run()
    assert not app.exception

    history = store.list_runs(project["id"])
    assert {item["run_name"] for item in history} == {"Candidate prompt", "Provider baseline"}
    live = next(store.get_run(item["id"]) for item in history if item["run_name"] == "Provider baseline")
    assert live["provider"] == "openai"
    assert live["model"] == "gpt-test"
    assert live["results"][0]["output"] == "Live response"



def test_failure_reason_summary_counts_occurrences_and_affected_cases():
    from promptbench.web_analytics import summarize_failure_reasons

    results = [
        EvaluationResult("case-1", False, ("Missing required phrase: 'safe'", "Output too short"), "bad"),
        EvaluationResult("case-2", False, ("Missing required phrase: 'safe'",), "bad"),
        EvaluationResult("case-3", True, (), "good"),
    ]

    assert summarize_failure_reasons(results) == [
        {"Failure reason": "Missing required phrase: 'safe'", "Occurrences": 2, "Affected cases": 2},
        {"Failure reason": "Output too short", "Occurrences": 1, "Affected cases": 1},
    ]


def test_builtin_failure_test_renders_failure_breakdown():
    app_path = Path(__file__).resolve().parents[1] / "web_app.py"
    app = AppTest.from_file(str(app_path)).run(timeout=15)
    next(button for button in app.button if button.label == "Run built-in failure-detection test").click().run()

    assert not app.exception
    assert any(item.value == "Failure reasons" for item in app.caption)

def test_html_report_escapes_user_content_and_includes_summary():
    from promptbench.web_reports import build_html_report

    report = build_html_report(
        [
            EvaluationResult(
                "<case>&",
                False,
                ("Missing <safe> & required",),
                "<script>alert('x')</script>",
            )
        ],
        "<PromptBench & report>",
        {"Provider": "test <provider>"},
    )

    assert "<title>&lt;PromptBench &amp; report&gt;</title>" in report
    assert "&lt;case&gt;&amp;" in report
    assert "Missing &lt;safe&gt; &amp; required" in report
    assert "&lt;script&gt;alert(&#x27;x&#x27;)&lt;/script&gt;" in report
    assert "<script>alert('x')</script>" not in report
    assert "0%" in report
    assert "test &lt;provider&gt;" in report

def test_filter_results_matches_status_and_case_id():
    from promptbench.web_analytics import filter_results

    results = [
        EvaluationResult("Support-A", False, ("Missing response",), "bad"),
        EvaluationResult("format-b", True, (), "good"),
        EvaluationResult("other-c", False, ("Too short",), "bad"),
    ]

    assert [item.id for item in filter_results(results, "Failed only")] == ["Support-A", "other-c"]
    assert [item.id for item in filter_results(results, "Passed only", "FORMAT")] == ["format-b"]
    assert filter_results(results, "All cases", "missing") == []


def test_charts_fallback_cleanly_when_altair_fails(monkeypatch):
    import altair

    store = WorkspaceStore()
    project = store.create_workspace("Fallback trend test")
    store.save_cases(project["id"], [TestCase("case-1", "Test prompt", {}, ())])
    store.save_run(
        project["id"],
        "Baseline",
        [EvaluationResult("case-1", True, (), "Saved response")],
        {"total": 1, "passed": 1, "failed": 0, "pass_rate": 1.0},
    )

    def boom(*args, **kwargs):
        raise RuntimeError("pandas incompatible on Python 3.14")

    monkeypatch.setattr(altair, "Chart", boom)
    app_path = Path(__file__).resolve().parents[1] / "web_app.py"
    app = AppTest.from_file(str(app_path)).run(timeout=15)
    assert not app.exception
    assert any("Pass rate across saved evaluations" in item.value for item in app.caption)

    next(button for button in app.button if button.label == "Run built-in failure-detection test").click().run()
    assert not app.exception

    next(button for button in app.button if button.label == "Run evaluation").click().run()
    assert not app.exception
    assert any(metric.label == "Pass rate" for metric in app.metric)

    next(button for button in app.button if button.label == "Compare prompt versions").click().run()
    assert not app.exception
    assert any(metric.label == "Baseline pass rate" for metric in app.metric)


def test_charts_fallback_cleanly_when_altair_unavailable(monkeypatch):
    import sys

    store = WorkspaceStore()
    project = store.create_workspace("Missing altair test")
    store.save_cases(project["id"], [TestCase("case-1", "Test prompt", {}, ())])
    store.save_run(
        project["id"],
        "Baseline",
        [EvaluationResult("case-1", True, (), "Saved response")],
        {"total": 1, "passed": 1, "failed": 0, "pass_rate": 1.0},
    )

    monkeypatch.setitem(sys.modules, "altair", None)
    app_path = Path(__file__).resolve().parents[1] / "web_app.py"
    app = AppTest.from_file(str(app_path)).run(timeout=15)
    assert not app.exception
    assert any("Pass rate across saved evaluations" in item.value for item in app.caption)

    next(button for button in app.button if button.label == "Run built-in failure-detection test").click().run()
    assert not app.exception

    next(button for button in app.button if button.label == "Run evaluation").click().run()
    assert not app.exception
    assert any(metric.label == "Pass rate" for metric in app.metric)

    next(button for button in app.button if button.label == "Compare prompt versions").click().run()
    assert not app.exception
    assert any(metric.label == "Baseline pass rate" for metric in app.metric)


def test_web_app_displays_authoritative_package_version():
    import re
    from importlib.metadata import version as pkg_version

    root = Path(__file__).resolve().parents[1]
    pyproject_text = (root / "pyproject.toml").read_text(encoding="utf-8")
    match = re.search(r'^version\s*=\s*"([^"]+)"', pyproject_text, re.MULTILINE)
    assert match is not None
    expected_version = match.group(1)
    assert pkg_version("promptbench-lite") == expected_version

    web_app_text = (root / "web_app.py").read_text(encoding="utf-8")
    assert f"v{expected_version}" not in web_app_text

    app = AppTest.from_file(str(root / "web_app.py")).run()
    assert not app.exception
    assert any(f"package release v{expected_version}" in item.value for item in app.caption)
