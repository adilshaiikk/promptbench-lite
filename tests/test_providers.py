import io
import json
import urllib.error

import pytest

from promptbench.core import TestCase
from promptbench import providers
from promptbench.providers import (
    GenerationRecord, ProviderError, generate_outputs, write_generation_files,
)


class FakeResponse:
    def __init__(self, payload):
        self.payload = json.dumps(payload).encode()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return self.payload


def test_generate_requires_api_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(ProviderError, match="OPENAI_API_KEY"):
        generate_outputs([TestCase("a", "hello", {})], "openai", "model")


@pytest.mark.parametrize("temperature", [2.1, float("nan"), float("inf"), True])
def test_generate_rejects_invalid_temperature(temperature):
    with pytest.raises(ValueError, match="temperature"):
        generate_outputs([], "openai", "model", temperature=temperature)


@pytest.mark.parametrize("kwargs", [
    {"timeout": 0}, {"timeout": float("inf")}, {"max_attempts": 0},
    {"max_attempts": 11}, {"retry_backoff": -1},
])
def test_generate_rejects_invalid_retry_settings(kwargs):
    with pytest.raises(ValueError):
        generate_outputs([], "openai", "model", **kwargs)


def test_write_generation_files(tmp_path):
    outputs, metrics = tmp_path / "out.jsonl", tmp_path / "metrics.json"
    write_generation_files(
        [GenerationRecord("a", "openai", "model", "hello", 123, 4, 5)],
        str(outputs), str(metrics),
    )
    assert json.loads(outputs.read_text()) == {"id": "a", "output": "hello"}
    data = json.loads(metrics.read_text())
    assert data["records"][0]["latency_ms"] == 123
    assert "api_key" not in metrics.read_text().lower()


def test_cli_generate_parser():
    from promptbench.cli import build_parser
    args = build_parser().parse_args([
        "generate", "cases.jsonl", "out.jsonl", "--provider", "gemini", "--model", "model"
    ])
    assert args.provider == "gemini" and args.temperature == 0.0
    assert args.max_attempts == 3


@pytest.mark.parametrize("provider,key_name,expected_url", [
    ("openai", "OPENAI_API_KEY", "https://api.openai.com/v1/chat/completions"),
    ("anthropic", "ANTHROPIC_API_KEY", "https://api.anthropic.com/v1/messages"),
    ("gemini", "GEMINI_API_KEY", "https://generativelanguage.googleapis.com/v1beta/models/model-x:generateContent"),
])
def test_provider_request_and_response_parsing(monkeypatch, provider, key_name, expected_url):
    monkeypatch.setenv(key_name, "test-secret")
    captured = {}

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["headers"] = {k.lower(): v for k, v in request.header_items()}
        captured["body"] = json.loads(request.data)
        captured["timeout"] = timeout
        if provider == "openai":
            payload = {"choices": [{"message": {"content": "answer"}}],
                       "usage": {"prompt_tokens": 11, "completion_tokens": 7}}
        elif provider == "anthropic":
            payload = {"content": [{"type": "text", "text": "answer"}],
                       "usage": {"input_tokens": 11, "output_tokens": 7}}
        else:
            payload = {"candidates": [{"content": {"parts": [{"text": "answer"}]}}],
                       "usageMetadata": {"promptTokenCount": 11, "candidatesTokenCount": 7}}
        return FakeResponse(payload)

    monkeypatch.setattr(providers.urllib.request, "urlopen", fake_urlopen)
    result = generate_outputs([TestCase("case-1", "prompt text", {})],
                              provider, "model-x", timeout=12)
    assert captured["url"] == expected_url
    assert captured["timeout"] == 12
    assert captured["body"]
    assert result[0].output == "answer"
    assert result[0].input_tokens == 11
    assert result[0].output_tokens == 7
    if provider == "gemini":
        assert captured["headers"]["x-goog-api-key"] == "test-secret"
        assert "test-secret" not in captured["url"]


def test_retries_transient_http_error_then_succeeds(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-secret")
    attempts = []

    def fake_urlopen(request, timeout):
        attempts.append(1)
        if len(attempts) == 1:
            raise urllib.error.HTTPError(request.full_url, 503, "busy", {}, io.BytesIO(b"busy"))
        return FakeResponse({"choices": [{"message": {"content": "recovered"}}]})

    monkeypatch.setattr(providers.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(providers.time, "sleep", lambda delay: None)
    result = generate_outputs([TestCase("a", "p", {})], "openai", "model")
    assert result[0].output == "recovered"
    assert len(attempts) == 2


def test_does_not_retry_permanent_http_error(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-secret")
    attempts = []

    def fake_urlopen(request, timeout):
        attempts.append(1)
        raise urllib.error.HTTPError(request.full_url, 401, "unauthorized", {}, io.BytesIO(b"unauthorized"))

    monkeypatch.setattr(providers.urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(ProviderError, match="HTTP 401"):
        generate_outputs([TestCase("a", "p", {})], "openai", "model")
    assert len(attempts) == 1


def test_retry_exhaustion_is_reported(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-secret")
    attempts = []

    def fake_urlopen(request, timeout):
        attempts.append(1)
        raise urllib.error.URLError("temporary network failure")

    monkeypatch.setattr(providers.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(providers.time, "sleep", lambda delay: None)
    with pytest.raises(ProviderError, match="after 2 attempts"):
        generate_outputs([TestCase("a", "p", {})], "openai", "model", max_attempts=2)
    assert len(attempts) == 2


@pytest.mark.parametrize("provider,payload", [
    ("openai", {"choices": []}),
    ("anthropic", {"content": [{"type": "image"}]}),
    ("gemini", {"candidates": []}),
])
def test_invalid_or_empty_provider_response_fails(monkeypatch, provider, payload):
    env = {"openai": "OPENAI_API_KEY", "anthropic": "ANTHROPIC_API_KEY",
           "gemini": "GEMINI_API_KEY"}[provider]
    monkeypatch.setenv(env, "test-secret")
    monkeypatch.setattr(providers.urllib.request, "urlopen",
                        lambda request, timeout: FakeResponse(payload))
    with pytest.raises(ProviderError, match="response|empty"):
        generate_outputs([TestCase("a", "p", {})], provider, "model")



def test_retry_after_header_is_honored(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-secret")
    delays = []
    attempts = []

    def fake_urlopen(request, timeout):
        attempts.append(1)
        if len(attempts) == 1:
            raise urllib.error.HTTPError(
                request.full_url, 429, "rate limited",
                {"Retry-After": "2"}, io.BytesIO(b"rate limited")
            )
        return FakeResponse({"choices": [{"message": {"content": "ok"}}]})

    monkeypatch.setattr(providers.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(providers.time, "sleep", delays.append)
    result = generate_outputs([TestCase("a", "p", {})], "openai", "model")
    assert result[0].output == "ok"
    assert delays == [2.0]
    assert len(attempts) == 2
