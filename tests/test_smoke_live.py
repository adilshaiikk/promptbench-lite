from __future__ import annotations

import http.client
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


@pytest.mark.parametrize(
    "bad_url",
    [
        "https://app.example.com?foo=bar",
        "https://app.example.com/?",
        "https://api.example.com#section",
        "https://api.example.com/#",
    ],
)
def test_url_with_query_or_fragment_returns_exit_code_2(bad_url, capsys):
    rc = smoke_live.main(["--streamlit-url", bad_url])
    assert rc == 2
    assert "query strings and fragments are not allowed" in capsys.readouterr().err


@pytest.mark.parametrize("bad_timeout", ["0", "-2.5", "nan", "inf", "-inf"])
def test_invalid_timeout_returns_exit_code_2(bad_timeout, capsys):
    rc = smoke_live.main(["--streamlit-url", "https://app.example.com", f"--timeout={bad_timeout}"])
    assert rc == 2
    assert "--timeout must be a finite positive number" in capsys.readouterr().err


@pytest.mark.parametrize("bad_timeout", [0.0, -1.0, float("nan"), float("inf"), float("-inf")])
def test_direct_request_rejects_invalid_timeout(bad_timeout):
    with pytest.raises(ValueError, match="Invalid timeout"):
        smoke_live._request("https://app.example.com/_stcore/health", timeout=bad_timeout)


def test_check_rate_limit_defaults_to_false():
    args = smoke_live.build_parser().parse_args(["--api-url", "https://api.example.com"])
    assert args.check_rate_limit is False


@pytest.mark.parametrize(
    "exc",
    [
        urllib.error.URLError("connection refused"),
        TimeoutError("timed out"),
        http.client.RemoteDisconnected("remote end closed connection"),
        http.client.IncompleteRead(b"partial"),
    ],
)
def test_fastapi_unreachable_service_fails_cleanly(monkeypatch, capsys, exc):
    def fake_urlopen(req: urllib.request.Request, timeout: float = 15.0):
        raise exc

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    rc = smoke_live.main(["--api-url", "https://api.example.com"])
    assert rc == 1
    assert "FAIL: Request failed" in capsys.readouterr().err


def test_http_error_with_unreadable_body_fails_cleanly(monkeypatch, capsys):
    err = _http_error("https://app.example.com/_stcore/health", 503, "")

    def broken_read():
        raise http.client.IncompleteRead(b"partial")

    monkeypatch.setattr(err, "read", broken_read)

    def fake_urlopen(req: urllib.request.Request, timeout: float = 15.0):
        raise err

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    rc = smoke_live.main(["--streamlit-url", "https://app.example.com"])
    assert rc == 1
    assert "expected 200, got 503" in capsys.readouterr().err


def test_check_fastapi_treats_whitespace_token_as_missing(monkeypatch):
    def fake_urlopen(req: urllib.request.Request, timeout: float = 15.0):
        if req.full_url.endswith("/health"):
            return _FakeResponse(200, json.dumps({"status": "ok"}))
        if req.full_url.endswith("/v1/generate"):
            raise _http_error(req.full_url, 401)
        raise AssertionError(f"Unexpected URL: {req.full_url}")

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    results = smoke_live.check_fastapi("https://api.example.com", access_token="   ")
    assert any(line.startswith("SKIP FastAPI POST /v1/generate") for line in results)


def test_check_fastapi_rejects_non_positive_rate_limit_attempts():
    with pytest.raises(ValueError, match="Invalid rate_limit_attempts"):
        smoke_live.check_fastapi(
            "https://api.example.com",
            access_token="secret-token",
            check_rate_limit=True,
            rate_limit_attempts=0,
        )


def test_fastapi_rate_limit_aborts_on_unexpected_status(monkeypatch, capsys):
    monkeypatch.setenv("PROMPTBENCH_ACCESS_TOKEN", "secret-token")
    rl_attempts = {"count": 0}

    def fake_urlopen(req: urllib.request.Request, timeout: float = 15.0):
        auth = req.headers.get("Authorization")
        payload = json.loads(req.data.decode("utf-8")) if req.data else None
        if req.full_url.endswith("/health"):
            return _FakeResponse(200, json.dumps({"status": "ok"}))
        if auth != "Bearer secret-token":
            raise _http_error(req.full_url, 401)
        if not payload or not payload.get("cases"):
            rl_attempts["count"] += 1
            if rl_attempts["count"] == 1:
                raise _http_error(req.full_url, 422)
            raise _http_error(req.full_url, 500)
        return _FakeResponse(200, json.dumps({"records": [{"id": "smoke-1", "output": "OK"}]}))

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    rc = smoke_live.main(
        ["--api-url", "https://api.example.com", "--check-rate-limit", "--rate-limit-attempts", "10"]
    )
    assert rc == 1
    assert rl_attempts["count"] == 2
    assert "expected 422 or 429, got 500" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("raw_url", "expected"),
    [
        ("https://example.com", "https://example.com"),
        ("https://app.example.com/", "https://app.example.com"),
        ("  https://api.example.com:8443/subpath/  ", "https://api.example.com:8443/subpath"),
        ("http://localhost:8000", "http://localhost:8000"),
        ("http://localhost:8501/", "http://localhost:8501"),
        ("http://127.0.0.1:8000/", "http://127.0.0.1:8000"),
    ],
)
def test_normalize_base_url_accepts_valid_https_and_http_localhost(raw_url, expected):
    assert smoke_live._normalize_base_url(raw_url) == expected


@pytest.mark.parametrize(
    "bad_url",
    [
        "https://user:password@example.com",
        "https://user@example.com",
        "https://:password@example.com",
        "ftp://user:password@example.com",
        "https://user:password@example.com?foo=bar",
    ],
)
def test_normalize_base_url_rejects_userinfo_without_leaking_credentials(bad_url, capsys):
    with pytest.raises(ValueError) as exc_info:
        smoke_live._normalize_base_url(bad_url)
    msg = str(exc_info.value)
    assert "embedded credentials" in msg
    assert "user" not in msg
    assert "password" not in msg

    rc = smoke_live.main(["--api-url", bad_url])
    assert rc == 2
    err = capsys.readouterr().err
    assert "embedded credentials" in err
    assert "user" not in err
    assert "password" not in err


@pytest.mark.parametrize(
    "bad_url",
    [
        "https://example.com?foo=bar",
        "https://example.com/?",
        "https://example.com#section",
        "https://example.com/#",
        "https://example.com/path?a=1#b",
    ],
)
def test_normalize_base_url_rejects_query_strings_and_fragments(bad_url):
    with pytest.raises(ValueError, match="query strings and fragments are not allowed"):
        smoke_live._normalize_base_url(bad_url)


@pytest.mark.parametrize(
    "bad_url",
    [
        "ftp://example.com",
        "ws://localhost:8000",
        "javascript:alert(1)",
        "",
        "   ",
        "not-a-url",
        "http://",
        "https://",
        "https://:8000",
        "https://[::1",
        "https://example.com:abc",
        "https://example.com:99999",
        "https://example.com:0",
    ],
)
def test_normalize_base_url_rejects_invalid_schemes_and_malformed_urls(bad_url):
    with pytest.raises(ValueError, match="Invalid URL"):
        smoke_live._normalize_base_url(bad_url)
