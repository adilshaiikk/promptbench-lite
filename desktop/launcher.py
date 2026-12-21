"""Lightweight native launcher for the local PromptBench Lite web app."""
from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path



def find_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def app_root() -> Path:
    if getattr(sys, "frozen", False):
        bundle_root = Path(sys._MEIPASS)
        if (bundle_root / "web_app.py").is_file():
            return bundle_root
        mac_resources = Path(sys.executable).resolve().parents[1] / "Resources"
        if (mac_resources / "web_app.py").is_file():
            return mac_resources
        raise FileNotFoundError("Bundled web_app.py was not found.")
    return Path(__file__).resolve().parents[1]


def server_is_ready(url: str) -> bool:
    try:
        with urllib.request.urlopen(f"{url}/_stcore/health", timeout=0.5) as response:
            return response.status == 200
    except OSError:
        return False


def write_smoke_log(message: str) -> None:
    log_path = os.environ.get("PROMPTBENCH_SMOKE_LOG")
    if log_path:
        Path(log_path).write_text(message, encoding="utf-8")


def stop_server(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)


def start_server(root: Path, port: int, capture_output: bool = False) -> subprocess.Popen[bytes]:
    environment = os.environ.copy()
    environment["STREAMLIT_SERVER_ADDRESS"] = "127.0.0.1"
    environment["STREAMLIT_SERVER_PORT"] = str(port)
    command = [sys.executable, "--server-child"] if getattr(sys, "frozen", False) else [
        sys.executable, str(Path(__file__).resolve()), "--server-child"
    ]
    try:
        return subprocess.Popen(command, cwd=root, env=environment, stdout=subprocess.PIPE if capture_output else None, stderr=subprocess.STDOUT if capture_output else None)
    except Exception as exc:
        write_smoke_log(f"Could not launch server child {command!r}: {exc!r}")
        raise


def main() -> int:
    if os.environ.get("PROMPTBENCH_SMOKE_TEST") == "1":
        write_smoke_log(f"Launcher entered main. Executable: {sys.executable}; args: {sys.argv!r}")
    root = app_root()
    if "--server-child" in sys.argv:
        port = int(os.environ["STREAMLIT_SERVER_PORT"])
        from streamlit.web.cli import main as streamlit_main

        sys.argv = [
            "streamlit",
            "run",
            str(root / "web_app.py"),
            "--server.address=127.0.0.1",
            f"--server.port={port}",
            "--global.developmentMode=false",
            "--server.headless=true",
            "--browser.gatherUsageStats=false",
            "--server.fileWatcherType=none",
        ]
        streamlit_main()
        return 0

    port = find_port()
    url = f"http://127.0.0.1:{port}"
    server_process = start_server(root, port)

    if os.environ.get("PROMPTBENCH_SMOKE_TEST") == "1":
        try:
            deadline = time.monotonic() + 60
            while time.monotonic() < deadline:
                if server_process.poll() is not None:
                    return server_process.returncode or 1
                if server_is_ready(url):
                    return 0
                time.sleep(0.25)
            print("PromptBench Lite server did not become ready.", file=sys.stderr)
            return 1
        finally:
            stop_server(server_process)
            if server_process.stdout is not None:
                output, _ = server_process.communicate()
                detail = output.decode(errors="replace") if output else ""
                write_smoke_log(f"Server child exit code: {server_process.returncode}\\n{detail}")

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

    def close() -> None:
        stop_server(server_process)
        window.destroy()

    window.protocol("WM_DELETE_WINDOW", close)

    def check_ready() -> None:
        nonlocal browser_opened
        if server_process.poll() is not None:
            status.config(text="PromptBench Lite stopped unexpectedly. Close this window and try again.")
            return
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
