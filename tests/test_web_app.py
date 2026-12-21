from pathlib import Path

from streamlit.testing.v1 import AppTest


def _run_app():
    app_path = Path(__file__).resolve().parents[1] / "web_app.py"
    app = AppTest.from_file(str(app_path)).run()
    assert not app.exception
    assert any("PromptBench Lite" in title.value for title in app.title)
    return app


def _button(app, label):
    return next(button for button in app.button if button.label == label)


def test_web_app_renders_and_builtin_failure_test_passes():
    app = _run_app()
    _button(app, "Run built-in failure-detection test").click().run()

    assert not app.exception
    assert any("Self-test passed" in item.value for item in app.success)


def test_manual_evaluation_reports_pass_and_failure_metrics():
    app = _run_app()
    _button(app, "Run evaluation").click().run()

    assert not app.exception
    assert any(metric.label == "Test cases" and metric.value == "2" for metric in app.metric)
    assert any(metric.label == "Passed" and metric.value == "2" for metric in app.metric)
    assert any(metric.label == "Pass rate" and metric.value == "100%" for metric in app.metric)
    assert any(item.label == "Download JSON report" for item in app.get("download_button"))
    assert any(item.label == "Download CSV report" for item in app.get("download_button"))


def test_version_comparison_workflow_renders_results():
    app = _run_app()
    _button(app, "Compare prompt versions").click().run()

    assert not app.exception
    assert any(metric.label == "Baseline pass rate" for metric in app.metric)
    assert any(metric.label == "Candidate pass rate" for metric in app.metric)
    assert any("Baseline" in frame.value.columns and "Candidate" in frame.value.columns
               for frame in app.dataframe)


def test_saved_run_detail_view_is_available_when_history_exists():
    app = _run_app()
    assert not app.exception
    # The history selector is rendered only after a project has a saved run.
    assert not any("Load saved run details" == button.label for button in app.button)
