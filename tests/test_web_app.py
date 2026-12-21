from streamlit.testing.v1 import AppTest


def test_web_app_renders_and_builtin_failure_test_passes():
    app = AppTest.from_file("web_app.py").run()

    assert not app.exception
    assert any("PromptBench Lite" in title.value for title in app.title)

    self_test = next(button for button in app.button if button.label == "Run built-in failure-detection test")
    self_test.click().run()

    assert not app.exception
    assert any(
        "Self-test passed" in item.value
        for item in app.success
    )
