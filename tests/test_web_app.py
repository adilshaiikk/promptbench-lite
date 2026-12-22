from pathlib import Path

from streamlit.testing.v1 import AppTest

from promptbench.core import EvaluationResult, TestCase
from promptbench.workspace import WorkspaceStore


def test_web_app_renders_and_builtin_failure_test_passes():
    app_path = Path(__file__).resolve().parents[1] / "web_app.py"
    app = AppTest.from_file(str(app_path)).run()

    assert not app.exception
    assert any("PromptBench Lite" in title.value for title in app.title)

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
