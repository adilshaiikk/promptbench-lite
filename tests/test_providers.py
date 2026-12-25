import io
import json
import urllib.error

import pytest

from promptbench.core import TestCase
from promptbench import providers
from promptbench.providers import (
    GenerationRecord, ProviderError, ProviderTarget, compare_providers, generate_outputs, write_generation_files,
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


def test_anthropic_max_tokens_is_configurable(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-secret")
    captured_bodies = []

    def fake_urlopen(request, timeout):
        captured_bodies.append(json.loads(request.data))
        return FakeResponse({"content": [{"type": "text", "text": "ok"}], "usage": {"input_tokens": 5, "output_tokens": 3}})

    monkeypatch.setattr(providers.urllib.request, "urlopen", fake_urlopen)
    generate_outputs([TestCase("a", "p", {})], "anthropic", "claude-3-5-haiku-latest")
    generate_outputs([TestCase("a", "p", {})], "anthropic", "claude-3-5-haiku-latest", max_tokens=4096)

    assert captured_bodies[0]["max_tokens"] == 1024
    assert captured_bodies[1]["max_tokens"] == 4096

    with pytest.raises(ValueError, match="max_tokens"):
        generate_outputs([TestCase("a", "p", {})], "anthropic", "claude-3-5-haiku-latest", max_tokens=0)
    with pytest.raises(ValueError, match="max_tokens"):
        generate_outputs([TestCase("a", "p", {})], "anthropic", "claude-3-5-haiku-latest", max_tokens=True)


def test_compare_providers_ranks_targets_and_cli(tmp_path):
    cases = [
        TestCase("c1", "Say hello", {"must_contain": ["hello"]}),
        TestCase("c2", "Say world", {"must_contain": ["world"]}),
    ]

    def fake_runner(cases_arg, provider, model, **kwargs):
        if provider == "openai":
            return [
                GenerationRecord("c1", provider, model, "hello", 50, 10, 5),
                GenerationRecord("c2", provider, model, "world", 70, 10, 5),
            ]
        return [
            GenerationRecord("c1", provider, model, "hello", 20, 8, 4),
            GenerationRecord("c2", provider, model, "missing", 30, 8, 4),
        ]

    report = compare_providers(
        cases,
        ["openai:gpt-4.1-mini", ProviderTarget("anthropic", "claude-3-5-haiku-latest")],
        runner=fake_runner,
    )
    assert report["best_target"] == "openai:gpt-4.1-mini"
    assert report["ranking"][0]["pass_rate"] == 1.0
    assert report["ranking"][1]["pass_rate"] == 0.5
    assert report["targets"][0]["avg_latency_ms"] == 60.0
    assert report["per_case"][1]["outcomes"]["anthropic:claude-3-5-haiku-latest"]["passed"] is False

    from promptbench.cli import build_parser
    args = build_parser().parse_args([
        "compare-providers",
        str(tmp_path / "cases.jsonl"),
        "--target", "openai:gpt-4.1-mini",
        "--target", "anthropic:claude-3-5-haiku-latest",
        "--max-tokens", "2048",
    ])
    assert args.max_tokens == 2048
    assert len(args.target) == 2


def test_generate_outputs_stops_between_cases_when_cancelled(monkeypatch):
    import threading

    monkeypatch.setenv("OPENAI_API_KEY", "test-secret")
    cancel_event = threading.Event()
    calls = 0

    def fake_urlopen(request, timeout):
        nonlocal calls
        calls += 1
        cancel_event.set()
        return FakeResponse({
            "choices": [{"message": {"content": "answer"}}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1},
        })

    monkeypatch.setattr(providers.urllib.request, "urlopen", fake_urlopen)
    cases = [TestCase("c1", "first", {}), TestCase("c2", "second", {})]
    with pytest.raises(ProviderError, match="cancelled"):
        generate_outputs(cases, "openai", "model-x", cancel_event=cancel_event)
    assert calls == 1


def test_generate_outputs_aborts_retry_backoff_when_cancelled(monkeypatch):
    import threading

    monkeypatch.setenv("OPENAI_API_KEY", "test-secret")
    cancel_event = threading.Event()
    attempts = 0

    def fake_urlopen(request, timeout):
        nonlocal attempts
        attempts += 1
        cancel_event.set()
        raise urllib.error.URLError("transient")

    monkeypatch.setattr(providers.urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(ProviderError, match="cancelled"):
        generate_outputs(
            [TestCase("c1", "first", {})],
            "openai",
            "model-x",
            max_attempts=3,
            retry_backoff=10.0,
            cancel_event=cancel_event,
        )
    assert attempts == 1
