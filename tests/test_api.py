import threading
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from api import main


@pytest.fixture(autouse=True)
def _reset_rate_buckets():
    with main._rate_lock:
        main._rate_buckets.clear()
    yield
    with main._rate_lock:
        main._rate_buckets.clear()


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("PROMPTBENCH_ACCESS_TOKEN", "test-access-token")
    return TestClient(main.app)


def test_health_is_public(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_generate_requires_access_token(client):
    response = client.post("/v1/generate", json={"cases": [{"id": "a", "prompt": "hello"}]})
    assert response.status_code == 401


def test_generate_rejects_missing_server_token(client, monkeypatch):
    monkeypatch.delenv("PROMPTBENCH_ACCESS_TOKEN")
    response = client.post(
        "/v1/generate",
        headers={"Authorization": "Bearer test-access-token"},
        json={"cases": [{"id": "a", "prompt": "hello"}]},
    )
    assert response.status_code == 503


def test_generate_calls_gemini_server_side(client, monkeypatch):
    captured = {}

    class Record:
        def to_dict(self):
            return {"id": "a", "provider": "gemini", "model": "gemini-2.5-flash", "output": "answer", "latency_ms": 12}

    def fake_generate(cases, provider, model, temperature, timeout, max_attempts):
        captured.update(provider=provider, model=model, prompt=cases[0].prompt)
        return [Record()]

    monkeypatch.setattr(main, "generate_outputs", fake_generate)
    response = client.post(
        "/v1/generate",
        headers={"Authorization": "Bearer test-access-token"},
        json={"cases": [{"id": "a", "prompt": "hello"}]},
    )
    assert response.status_code == 200
    assert response.json()["records"][0]["output"] == "answer"
    assert captured == {"provider": "gemini", "model": "gemini-2.5-flash", "prompt": "hello"}


def test_generate_rejects_duplicate_ids(client):
    response = client.post(
        "/v1/generate",
        headers={"Authorization": "Bearer test-access-token"},
        json={"cases": [{"id": "a", "prompt": "one"}, {"id": "a", "prompt": "two"}]},
    )
    assert response.status_code == 422


def test_generate_limits_batch_size(client):
    cases = [{"id": str(i), "prompt": "hello"} for i in range(11)]
    response = client.post(
        "/v1/generate",
        headers={"Authorization": "Bearer test-access-token"},
        json={"cases": cases},
    )
    assert response.status_code == 422


def _make_request(client_host: str | None, x_forwarded_for: str | None = None):
    headers = {"x-forwarded-for": x_forwarded_for} if x_forwarded_for is not None else {}
    client_info = SimpleNamespace(host=client_host) if client_host is not None else None
    return SimpleNamespace(client=client_info, headers=headers)


def test_resolve_client_ip_direct_client(monkeypatch):
    monkeypatch.delenv("PROMPTBENCH_TRUSTED_PROXIES", raising=False)
    req = _make_request("203.0.113.10")
    assert main._resolve_client_ip(req) == "203.0.113.10"


def test_resolve_client_ip_trusted_proxy(monkeypatch):
    monkeypatch.setenv("PROMPTBENCH_TRUSTED_PROXIES", "10.0.0.0/8,127.0.0.1")
    req = _make_request("10.0.0.5", "198.51.100.42")
    assert main._resolve_client_ip(req) == "198.51.100.42"


def test_resolve_client_ip_untrusted_forwarded_header(monkeypatch):
    monkeypatch.setenv("PROMPTBENCH_TRUSTED_PROXIES", "10.0.0.0/8")
    req = _make_request("203.0.113.10", "198.51.100.42")
    assert main._resolve_client_ip(req) == "203.0.113.10"


def test_resolve_client_ip_multiple_forwarded_values(monkeypatch):
    monkeypatch.setenv("PROMPTBENCH_TRUSTED_PROXIES", "10.0.0.0/8")
    req = _make_request("10.0.0.5", "198.51.100.1, 203.0.113.7, 10.0.0.2")
    assert main._resolve_client_ip(req) == "203.0.113.7"


def test_resolve_client_ip_malformed_forwarded_header(monkeypatch):
    monkeypatch.setenv("PROMPTBENCH_TRUSTED_PROXIES", "10.0.0.0/8")
    req = _make_request("10.0.0.5", "198.51.100.1, not-an-ip")
    assert main._resolve_client_ip(req) == "10.0.0.5"


def test_resolve_client_ip_missing_client_info(monkeypatch):
    monkeypatch.setenv("PROMPTBENCH_TRUSTED_PROXIES", "10.0.0.0/8")
    req = _make_request(None, "198.51.100.42")
    assert main._resolve_client_ip(req) == "unknown"


def test_rate_limit_independent_buckets_for_trusted_clients(client, monkeypatch):
    monkeypatch.setenv("PROMPTBENCH_TRUSTED_PROXIES", "testclient,127.0.0.1,::1")
    monkeypatch.setenv("PROMPTBENCH_RATE_LIMIT_MAX", "1")
    monkeypatch.setenv("PROMPTBENCH_RATE_LIMIT_WINDOW", "60")

    # TestClient uses client.host == "testclient" (non-IP); verify with direct _check_rate_limit calls on trusted IP
    monkeypatch.setenv("PROMPTBENCH_TRUSTED_PROXIES", "10.0.0.0/8")
    req_a = _make_request("10.0.0.5", "198.51.100.1")
    req_b = _make_request("10.0.0.5", "198.51.100.2")

    main._check_rate_limit(req_a, "Bearer tok")
    with pytest.raises(main.HTTPException) as exc_info:
        main._check_rate_limit(req_a, "Bearer tok")
    assert exc_info.value.status_code == 429

    # Distinct forwarded client behind same trusted proxy still has its own quota
    main._check_rate_limit(req_b, "Bearer tok")


def test_rate_limit_existing_behavior_intact(client, monkeypatch):
    monkeypatch.setenv("PROMPTBENCH_RATE_LIMIT_MAX", "2")
    monkeypatch.setenv("PROMPTBENCH_RATE_LIMIT_WINDOW", "60")

    class Record:
        def to_dict(self):
            return {"id": "a", "provider": "gemini", "model": "gemini-2.5-flash", "output": "ok", "latency_ms": 1}

    monkeypatch.setattr(main, "generate_outputs", lambda *args, **kwargs: [Record()])

    for _ in range(2):
        resp = client.post(
            "/v1/generate",
            headers={"Authorization": "Bearer test-access-token"},
            json={"cases": [{"id": "a", "prompt": "hello"}]},
        )
        assert resp.status_code == 200

    limited = client.post(
        "/v1/generate",
        headers={"Authorization": "Bearer test-access-token"},
        json={"cases": [{"id": "a", "prompt": "hello"}]},
    )
    assert limited.status_code == 429


def test_generate_timeout_sets_cancel_event(client, monkeypatch):
    monkeypatch.setenv("PROMPTBENCH_GENERATE_TIMEOUT", "0.05")
    captured_events: list[threading.Event] = []
    started = threading.Event()

    def slow_generate(cases, provider, model, temperature, timeout, max_attempts, max_tokens=1024, cancel_event=None):
        captured_events.append(cancel_event)
        started.set()
        cancel_event.wait(timeout=2.0)
        raise main.ProviderError("cancelled")

    monkeypatch.setattr(main, "generate_outputs", slow_generate)
    response = client.post(
        "/v1/generate",
        headers={"Authorization": "Bearer test-access-token"},
        json={"cases": [{"id": "a", "prompt": "hello"}]},
    )
    assert response.status_code == 504
    assert started.is_set()
    assert len(captured_events) == 1
    assert captured_events[0].is_set()
