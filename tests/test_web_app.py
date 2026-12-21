from pathlib import Path

from streamlit.testing.v1 import AppTest


def test_web_app_renders_and_builtin_failure_test_passes():
    app_path = Path(__file__).resolve().parents[1] / "web_app.py"
    app = AppTest.from_file(str(app_path)).run()

    assert not app.exception
    assert any("PromptBench Lite" in title.value for title in app.title)

    self_test = next(button for button in app.button if button.label == "Run built-in failure-detection test")
    self_test.click().run()

    assert not app.exception
    assert any("Self-test passed" in item.value for item in app.success)
