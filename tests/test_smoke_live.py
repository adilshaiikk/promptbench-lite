from __future__ import annotations

import importlib.util
import io
import json
import urllib.error
import urllib.request
from pathlib import Path

import pytest

_SMOKE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "smoke_live.py"
_SPEC = importlib.util.spec_from_file_location("smoke_live", _SMOKE_PATH)
assert _SPEC is not None and _SPEC.loader is not None
smoke_live = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(smoke_live)


class _FakeResponse:
    def __init__(self, status: int, body: str = "") -> None:
        self.status = status
        self._raw = body.encode("utf-8")

    def read(self) -> bytes:
        return self._raw

    def getcode(self) -> int:
        return self.status

    def __enter__(self) -> _FakeResponse:
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None


def _http_error(url: str, code: int, body: str = "") -> urllib.error.HTTPError:
    return urllib.error.HTTPError(
        url=url,
        code=code,
        msg=f"HTTP {code}",
        hdrs=None,
        fp=io.BytesIO(body.encode("utf-8")),
    )


def test_missing_urls_returns_exit_code_2(capsys):
    rc = smoke_live.main([])
    assert rc == 2
    captured = capsys.readouterr()
    assert "at least one of --streamlit-url or --api-url" in captured.err


def test_invalid_url_scheme_returns_exit_code_2(capsys):
    rc = smoke_live.main(["--streamlit-url", "ftp://example.com"])
    assert rc == 2
    captured = capsys.readouterr()
    assert "Invalid URL" in captured.err


def test_streamlit_only_checks_stcore_health_and_never_v1_generate(monkeypatch, capsys):
    seen: list[tuple[str, str]] = []

    def fake_urlopen(req: urllib.request.Request, timeout: float = 15.0):
        seen.append((req.get_method(), req.full_url))
        assert req.full_url == "https://app.example.com/_stcore/health"
        return _FakeResponse(200, "ok")

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    rc = smoke_live.main(["--streamlit-url", "https://app.example.com/"])
    assert rc == 0
    assert seen == [("GET", "https://app.example.com/_stcore/health")]
    assert not any("/v1/generate" in url for _, url in seen)
    out = capsys.readouterr().out
    assert "PASS Streamlit GET /_stcore/health -> 200" in out


def test_streamlit_non_200_fails(monkeypatch, capsys):
    def fake_urlopen(req: urllib.request.Request, timeout: float = 15.0):
        raise _http_error(req.full_url, 503, "unavailable")

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    rc = smoke_live.main(["--streamlit-url", "https://app.example.com"])
    assert rc == 1
    assert "expected 200, got 503" in capsys.readouterr().err


def test_streamlit_network_error_fails(monkeypatch, capsys):
    def fake_urlopen(req: urllib.request.Request, timeout: float = 15.0):
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    rc = smoke_live.main(["--streamlit-url", "https://app.example.com"])
    assert rc == 1
    assert "Request failed" in capsys.readouterr().err


def test_fastapi_full_check_with_token(monkeypatch, capsys):
    monkeypatch.setenv("PROMPTBENCH_ACCESS_TOKEN", "secret-token")
    calls: list[tuple[str, str, str | None, dict | None]] = []

    def fake_urlopen(req: urllib.request.Request, timeout: float = 15.0):
        auth = req.headers.get("Authorization")
        payload = json.loads(req.data.decode("utf-8")) if req.data else None
        calls.append((req.get_method(), req.full_url, auth, payload))

        if req.full_url.endswith("/health"):
            return _FakeResponse(200, json.dumps({"status": "ok", "service": "promptbench-lite-api"}))
        if req.full_url.endswith("/v1/generate"):
            if auth != "Bearer secret-token":
                raise _http_error(req.full_url, 401, '{"detail":"Invalid or missing API access token"}')
            if not payload or not payload.get("cases"):
                raise _http_error(req.full_url, 422, '{"detail":"validation error"}')
            return _FakeResponse(200, json.dumps({"records": [{"id": "smoke-1", "output": "OK"}]}))
        raise AssertionError(f"Unexpected URL: {req.full_url}")

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    rc = smoke_live.main(["--api-url", "https://api.example.com/"])
    assert rc == 0
    assert [url for _, url, _, _ in calls] == [
        "https://api.example.com/health",
        "https://api.example.com/v1/generate",
        "https://api.example.com/v1/generate",
        "https://api.example.com/v1/generate",
    ]
    out = capsys.readouterr().out
    assert "PASS FastAPI GET /health -> 200" in out
    assert "PASS FastAPI POST /v1/generate (unauth) -> 401" in out
    assert "PASS FastAPI POST /v1/generate (invalid payload) -> 422" in out
    assert "PASS FastAPI POST /v1/generate (auth) -> 200" in out
    assert "secret-token" not in out


def test_fastapi_without_token_runs_public_and_unauth_and_skips_auth(monkeypatch, capsys):
    monkeypatch.delenv("PROMPTBENCH_ACCESS_TOKEN", raising=False)
    calls: list[str] = []

    def fake_urlopen(req: urllib.request.Request, timeout: float = 15.0):
        calls.append(req.full_url)
        if req.full_url.endswith("/health"):
            return _FakeResponse(200, json.dumps({"status": "ok"}))
        if req.full_url.endswith("/v1/generate"):
            raise _http_error(req.full_url, 401)
        raise AssertionError(f"Unexpected URL: {req.full_url}")

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    rc = smoke_live.main(["--api-url", "https://api.example.com"])
    assert rc == 0
    assert calls == [
        "https://api.example.com/health",
        "https://api.example.com/v1/generate",
    ]
    out = capsys.readouterr().out
    assert "SKIP FastAPI POST /v1/generate" in out


def test_fastapi_rate_limit_optional_check(monkeypatch, capsys):
    monkeypatch.setenv("PROMPTBENCH_ACCESS_TOKEN", "secret-token")
    rl_counter = {"count": 0}

    def fake_urlopen(req: urllib.request.Request, timeout: float = 15.0):
        auth = req.headers.get("Authorization")
        payload = json.loads(req.data.decode("utf-8")) if req.data else None
        if req.full_url.endswith("/health"):
            return _FakeResponse(200, json.dumps({"status": "ok"}))
        if auth != "Bearer secret-token":
            raise _http_error(req.full_url, 401)
        if not payload or not payload.get("cases"):
            rl_counter["count"] += 1
            if rl_counter["count"] >= 4:
                raise _http_error(req.full_url, 429)
            raise _http_error(req.full_url, 422)
        return _FakeResponse(200, json.dumps({"records": [{"id": "smoke-1", "output": "OK"}]}))

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    rc = smoke_live.main(
        ["--api-url", "https://api.example.com", "--check-rate-limit", "--rate-limit-attempts", "5"]
    )
    assert rc == 0
    out = capsys.readouterr().out
    assert "PASS FastAPI POST /v1/generate (rate limit) -> 429" in out


def test_fastapi_rate_limit_requires_token(monkeypatch, capsys):
    monkeypatch.delenv("PROMPTBENCH_ACCESS_TOKEN", raising=False)

    def fake_urlopen(req: urllib.request.Request, timeout: float = 15.0):
        if req.full_url.endswith("/health"):
            return _FakeResponse(200, json.dumps({"status": "ok"}))
        raise _http_error(req.full_url, 401)

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    rc = smoke_live.main(["--api-url", "https://api.example.com", "--check-rate-limit"])
    assert rc == 1
    assert "PROMPTBENCH_ACCESS_TOKEN must be set" in capsys.readouterr().err


def test_combined_streamlit_and_fastapi_urls(monkeypatch, capsys):
    monkeypatch.setenv("PROMPTBENCH_ACCESS_TOKEN", "secret-token")

    def fake_urlopen(req: urllib.request.Request, timeout: float = 15.0):
        if req.full_url == "https://ui.example.com/_stcore/health":
            return _FakeResponse(200, "ok")
        if req.full_url == "https://api.example.com/health":
            return _FakeResponse(200, json.dumps({"status": "ok"}))
        if req.full_url == "https://api.example.com/v1/generate":
            auth = req.headers.get("Authorization")
            payload = json.loads(req.data.decode("utf-8")) if req.data else None
            if auth != "Bearer secret-token":
                raise _http_error(req.full_url, 401)
            if not payload or not payload.get("cases"):
                raise _http_error(req.full_url, 422)
            return _FakeResponse(200, json.dumps({"records": [{"id": "smoke-1", "output": "OK"}]}))
        raise AssertionError(f"Unexpected URL: {req.full_url}")

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    rc = smoke_live.main(
        ["--streamlit-url", "https://ui.example.com", "--api-url", "https://api.example.com"]
    )
    assert rc == 0
    out = capsys.readouterr().out
    assert "PASS Streamlit GET /_stcore/health -> 200" in out
    assert "PASS FastAPI POST /v1/generate (auth) -> 200" in out
