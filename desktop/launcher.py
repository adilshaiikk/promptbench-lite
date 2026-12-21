"""Native desktop shell for the existing local Streamlit application."""
from __future__ import annotations

import socket
import sys
import threading
import time
import urllib.request
from pathlib import Path

from streamlit.web import bootstrap


def find_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def app_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parents[1]


def main() -> int:
    from PySide6.QtCore import QTimer, QUrl
    from PySide6.QtWidgets import QApplication, QLabel, QMainWindow
    from PySide6.QtWebEngineWidgets import QWebEngineView

    root = app_root()
    port = find_port()
    app = QApplication(sys.argv)
    window = QMainWindow()
    window.setWindowTitle("PromptBench Lite")
    window.resize(1380, 900)
    view = QWebEngineView()
    status = QLabel("Starting PromptBench Lite…")
    window.setCentralWidget(view)

    options = {
        "server.address": "127.0.0.1",
        "server.port": port,
        "server.headless": True,
        "browser.gatherUsageStats": False,
        "server.fileWatcherType": "none",
    }

    def run_streamlit() -> None:
        try:
            bootstrap.run(str(root / "web_app.py"), False, [], options)
        except Exception as exc:
            print(f"PromptBench Lite server failed: {exc}", file=sys.stderr)

    threading.Thread(target=run_streamlit, name="promptbench-streamlit", daemon=True).start()
    started_at = time.monotonic()

    def check_ready() -> None:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/_stcore/health", timeout=0.5) as response:
                if response.status == 200:
                    view.setUrl(QUrl(f"http://127.0.0.1:{port}"))
                    timer.stop()
                    return
        except OSError:
            pass
        if time.monotonic() - started_at > 45:
            timer.stop()
            status.setText("The local app did not start. Close and try again.")
            window.setCentralWidget(status)

    timer = QTimer(window)
    timer.timeout.connect(check_ready)
    timer.start(250)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
