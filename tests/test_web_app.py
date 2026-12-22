from pathlib import Path

from streamlit.testing.v1 import AppTest

from promptbench.core import EvaluationResult, TestCase
from promptbench.workspace import WorkspaceStore


def test_web_app_renders_and_builtin_failure_test_passes():
    app_path = Path(__file__).resolve().parents[1] / "web_app.py"
    app = AppTest.from_file(str(app_path)).run()

    assert not app.exception
    assert any("PromptBench Lite" in title.value for title in app.title)
    assert any(item.label == "Choose model outputs" for item in app.get("file_uploader"))
    download_labels = {button.label for button in app.get("download_button")}
    assert "Download CSV template" in download_labels
    assert "Export test set as JSON" in download_labels
    assert "Export test set as CSV" in download_labels

    self_test = next(button for button in app.button if button.label == "Run built-in failure-detection test")
    self_test.click().run()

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
    app = AppTest.from_file(str(app_path)).run()

    assert not app.exception
    assert any(item.label == "Open saved evaluation" for item in app.selectbox)
    assert any(item.label == "Download saved run report" for item in app.get("download_button"))

    assert any("Pass rate across saved evaluations" in item.value for item in app.caption)


def test_prompt_version_comparison_renders_visualization():
    app_path = Path(__file__).resolve().parents[1] / "web_app.py"
    app = AppTest.from_file(str(app_path)).run()
    compare = next(button for button in app.button if button.label == "Compare prompt versions")
    compare.click().run()

    assert not app.exception
    assert any(metric.label == "Baseline pass rate" for metric in app.metric)
    assert any(metric.label == "Candidate pass rate" for metric in app.metric)


def test_manual_evaluation_outcome_chart_renders():
    app_path = Path(__file__).resolve().parents[1] / "web_app.py"
    app = AppTest.from_file(str(app_path)).run()
    run_evaluation = next(button for button in app.button if button.label == "Run evaluation")
    run_evaluation.click().run()

    assert not app.exception
    assert any(metric.label == "Pass rate" for metric in app.metric)
    assert any(item.value == "Case outcomes" for item in app.caption)


def test_manual_and_live_evaluations_save_named_runs(monkeypatch, tmp_path):
    monkeypatch.setenv("PROMPTBENCH_DB_PATH", str(tmp_path / "workspace.sqlite3"))
    store = WorkspaceStore()
    project = store.create_workspace("Saved evaluations")

    app_path = Path(__file__).resolve().parents[1] / "web_app.py"
    app = AppTest.from_file(str(app_path)).run()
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


def test_manual_evaluation_reports_missing_and_unexpected_response_ids():
    app_path = Path(__file__).resolve().parents[1] / "web_app.py"
    app = AppTest.from_file(str(app_path)).run()
    app.session_state["output_editor"] = [
        {"id": "support-001", "output": "A response for the known case."},
        {"id": "unused-001", "output": "An answer without a matching test."},
    ]
    app.run()

    run_evaluation = next(button for button in app.button if button.label == "Run evaluation")
    run_evaluation.click().run()

    assert not app.exception
    assert any("Response coverage: 1/2" in item.value for item in app.caption)
    messages = [item.value for item in app.get("warning")]
    assert any("format-001" in message and "count as failed" in message for message in messages)
    assert any("unused-001" in message for message in messages)
