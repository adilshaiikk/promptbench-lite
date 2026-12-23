import pytest
from fastapi.testclient import TestClient

from api import main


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
