"""Standard-library adapters for OpenAI, Anthropic, and Gemini APIs.

Requests are retried only for transient transport failures, HTTP 429, and 5xx
responses. The retry policy is deliberately bounded to avoid runaway charges.
"""
from __future__ import annotations

import json
import math
import os
import random
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass
from email.utils import parsedate_to_datetime
from datetime import datetime, timezone
from typing import Any

from .core import TestCase


class ProviderError(RuntimeError):
    """Provider configuration, transport, or response error."""


@dataclass(frozen=True)
class GenerationRecord:
    id: str
    provider: str
    model: str
    output: str
    latency_ms: int
    input_tokens: int | None = None
    output_tokens: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


_CONFIG = {
    "openai": ("OPENAI_API_KEY", "https://api.openai.com/v1/chat/completions"),
    "anthropic": ("ANTHROPIC_API_KEY", "https://api.anthropic.com/v1/messages"),
    "gemini": (
        "GEMINI_API_KEY",
        "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
    ),
}
_RETRYABLE_STATUS = {429, 500, 502, 503, 504}


def _retry_after(value: str | None) -> float | None:
    if not value:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        try:
            retry_at = parsedate_to_datetime(value)
            if retry_at.tzinfo is None:
                retry_at = retry_at.replace(tzinfo=timezone.utc)
            return max(0.0, (retry_at - datetime.now(timezone.utc)).total_seconds())
        except (TypeError, ValueError, OverflowError):
            return None


def _decode_response(provider: str, payload: Any) -> tuple[str, int | None, int | None]:
    try:
        if provider == "openai":
            output = payload["choices"][0]["message"]["content"]
            usage = payload.get("usage") or {}
            input_tokens, output_tokens = usage.get("prompt_tokens"), usage.get("completion_tokens")
        elif provider == "anthropic":
            output = "".join(
                part.get("text", "") for part in payload["content"]
                if part.get("type") == "text"
            )
            usage = payload.get("usage") or {}
            input_tokens, output_tokens = usage.get("input_tokens"), usage.get("output_tokens")
        else:
            output = "".join(
                part.get("text", "")
                for part in payload["candidates"][0]["content"]["parts"]
            )
            usage = payload.get("usageMetadata") or {}
            input_tokens, output_tokens = usage.get("promptTokenCount"), usage.get("candidatesTokenCount")
    except (KeyError, IndexError, TypeError, AttributeError) as exc:
        raise ProviderError(
            f"{provider} returned an unexpected response shape (possibly a blocked or empty response)"
        ) from exc
    if not isinstance(output, str) or not output.strip():
        raise ProviderError(f"{provider} returned an empty or non-text response")
    for label, count in (("input", input_tokens), ("output", output_tokens)):
        if count is not None and (isinstance(count, bool) or not isinstance(count, int) or count < 0):
            raise ProviderError(f"{provider} returned invalid {label} token usage")
    return output, input_tokens, output_tokens


def _request(
    provider: str,
    model: str,
    prompt: str,
    temperature: float,
    timeout: float,
    max_attempts: int = 3,
    retry_backoff: float = 1.0,
) -> tuple[str, int | None, int | None, int]:
    if provider not in _CONFIG:
        raise ProviderError(f"Unsupported provider: {provider}")
    if not isinstance(model, str) or not model.strip():
        raise ValueError("model must be a non-empty string")
    env_name, endpoint = _CONFIG[provider]
    key = os.environ.get(env_name)
    if not key:
        raise ProviderError(f"Missing API key: set the {env_name} environment variable")

    if provider == "openai":
        url = endpoint
        headers = {"Authorization": f"Bearer {key}"}
        body = {"model": model, "messages": [{"role": "user", "content": prompt}], "temperature": temperature}
    elif provider == "anthropic":
        url = endpoint
        headers = {"x-api-key": key, "anthropic-version": "2023-06-01"}
        body = {"model": model, "max_tokens": 1024, "messages": [{"role": "user", "content": prompt}], "temperature": temperature}
    else:
        encoded_model = urllib.parse.quote(model, safe="-._")
        url = endpoint.format(model=encoded_model)
        headers = {"x-goog-api-key": key}
        body = {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"temperature": temperature}}

    request = urllib.request.Request(
        url, data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers}, method="POST",
    )
    started = time.perf_counter()
    for attempt in range(max_attempts):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
            latency = round((time.perf_counter() - started) * 1000)
            output, input_tokens, output_tokens = _decode_response(provider, payload)
            return output, input_tokens, output_tokens, latency
        except urllib.error.HTTPError as exc:
            detail = exc.read(2048).decode("utf-8", errors="replace")
            if exc.code not in _RETRYABLE_STATUS or attempt + 1 >= max_attempts:
                raise ProviderError(f"{provider} API returned HTTP {exc.code}: {detail}") from exc
            delay = _retry_after(exc.headers.get("Retry-After")) if exc.headers else None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            if attempt + 1 >= max_attempts:
                raise ProviderError(f"{provider} request failed after {max_attempts} attempts: {exc}") from exc
            delay = None
        except json.JSONDecodeError as exc:
            raise ProviderError(f"{provider} returned invalid JSON: {exc.msg}") from exc

        if delay is None:
            delay = retry_backoff * (2 ** attempt) + random.uniform(0, retry_backoff * 0.1)
        time.sleep(min(delay, 30.0))

    raise ProviderError(f"{provider} request failed after {max_attempts} attempts")


def generate_outputs(
    cases: list[TestCase],
    provider: str,
    model: str,
    temperature: float = 0.0,
    timeout: float = 60.0,
    max_attempts: int = 3,
    retry_backoff: float = 1.0,
) -> list[GenerationRecord]:
    if isinstance(temperature, bool) or not isinstance(temperature, (int, float)) or not math.isfinite(temperature) or not 0 <= temperature <= 2:
        raise ValueError("temperature must be a finite number between 0 and 2")
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("timeout must be a finite number greater than zero")
    if isinstance(max_attempts, bool) or not isinstance(max_attempts, int) or not 1 <= max_attempts <= 10:
        raise ValueError("max_attempts must be an integer between 1 and 10")
    if isinstance(retry_backoff, bool) or not isinstance(retry_backoff, (int, float)) or not math.isfinite(retry_backoff) or retry_backoff < 0:
        raise ValueError("retry_backoff must be a finite non-negative number")

    records = []
    for case in cases:
        output, input_tokens, output_tokens, latency = _request(
            provider, model, case.prompt, float(temperature), float(timeout),
            max_attempts=max_attempts, retry_backoff=float(retry_backoff),
        )
        records.append(GenerationRecord(
            case.id, provider, model, output, latency, input_tokens, output_tokens
        ))
    return records


def write_generation_files(
    records: list[GenerationRecord], outputs_path: str, metrics_path: str | None = None
) -> None:
    with open(outputs_path, "w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(
                {"id": record.id, "output": record.output}, ensure_ascii=False
            ) + "\n")
    if metrics_path:
        with open(metrics_path, "w", encoding="utf-8") as handle:
            json.dump({"records": [record.to_dict() for record in records]},
                      handle, indent=2, ensure_ascii=False)
            handle.write("\n")
