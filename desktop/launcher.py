"""Lightweight native launcher for the local PromptBench Lite web app."""
from __future__ import annotations

import os
import socket
import sys
import threading
import time
import urllib.request
import webbrowser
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


def server_is_ready(url: str) -> bool:
    try:
        with urllib.request.urlopen(f"{url}/_stcore/health", timeout=0.5) as response:
            return response.status == 200
    except OSError:
        return False


def main() -> int:
    root = app_root()
    port = find_port()
    url = f"http://127.0.0.1:{port}"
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

    if os.environ.get("PROMPTBENCH_SMOKE_TEST") == "1":
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            if server_is_ready(url):
                return 0
            time.sleep(0.25)
        print("PromptBench Lite server did not become ready.", file=sys.stderr)
        return 1

    import tkinter as tk
    from tkinter import ttk

    window = tk.Tk()
    window.title("PromptBench Lite")
    window.geometry("440x190")
    window.minsize(400, 170)

    frame = ttk.Frame(window, padding=24)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text="PromptBench Lite", font=("TkDefaultFont", 16, "bold")).pack(anchor="w")
    status = ttk.Label(frame, text="Starting your local workspace…", wraplength=390)
    status.pack(anchor="w", pady=(12, 16))
    open_button = ttk.Button(frame, text="Open PromptBench Lite", command=lambda: webbrowser.open(url))
    open_button.pack(anchor="w")
    open_button.state(["disabled"])

    started_at = time.monotonic()
    browser_opened = False

    def check_ready() -> None:
        nonlocal browser_opened
        if server_is_ready(url):
            status.config(text="Your local workspace is ready.")
            open_button.state(["!disabled"])
            if not browser_opened:
                browser_opened = True
                webbrowser.open(url)
            return
        if time.monotonic() - started_at > 60:
            status.config(text="PromptBench Lite did not start. Close this window and try again.")
            return
        window.after(250, check_ready)

    window.after(250, check_ready)
    window.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
