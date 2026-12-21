"""Native desktop shell for the existing local Streamlit application."""
from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtWidgets import QApplication, QLabel, QMainWindow, QMessageBox, QVBoxLayout, QWidget
from PySide6.QtWebEngineWidgets import QWebEngineView


def find_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def app_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parents[1]


def main() -> int:
    root = app_root()
    port = find_port()
    app = QApplication(sys.argv)
    window = QMainWindow()
    window.setWindowTitle("PromptBench Lite")
    window.resize(1380, 900)
    view = QWebEngineView()
    view.setUrl(QUrl("about:blank"))
    window.setCentralWidget(view)

    command = [
        sys.executable, "-m", "streamlit", "run", str(root / "web_app.py"),
        "--server.address", "127.0.0.1", "--server.port", str(port),
        "--server.headless", "true", "--browser.gatherUsageStats", "false",
    ]
    env = os.environ.copy()
    env["PYTHONPATH"] = str(root / "src") + os.pathsep + env.get("PYTHONPATH", "")
    process = subprocess.Popen(command, cwd=str(root), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def poll(tries: int = 80) -> bool:
        url = f"http://127.0.0.1:{port}/_stcore/health"
        for _ in range(tries):
            if process.poll() is not None:
                return False
            try:
                with urllib.request.urlopen(url, timeout=1) as response:
                    if response.status == 200:
                        view.setUrl(QUrl(f"http://127.0.0.1:{port}"))
                        return True
            except OSError:
                time.sleep(0.25)
        return False

    window.show()
    if not poll():
        QMessageBox.critical(window, "PromptBench Lite", "The local app did not start. Please try again.")
    window.destroyed.connect(lambda: process.terminate() if process.poll() is None else None)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
