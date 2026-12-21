from pathlib import Path
import importlib.util
import socket


def _load_launcher():
    path = Path(__file__).resolve().parents[1] / "desktop" / "launcher.py"
    spec = importlib.util.spec_from_file_location("promptbench_desktop_launcher", path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


def test_launcher_finds_available_loopback_port():
    launcher = _load_launcher()
    port = launcher.find_port()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", port))


def test_source_launcher_resolves_repository_root():
    launcher = _load_launcher()
    assert launcher.app_root() == Path(__file__).resolve().parents[1]
