"""Standard-library adapters for OpenAI, Anthropic, and Gemini APIs.

Requests are retried only for transient transport failures, HTTP 429, and 5xx
responses. The retry policy is deliberately bounded to avoid runaway charges.
"""
from __future__ import annotations

import json
import math
import os
import random
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Callable, Sequence

from .core import TestCase, evaluate_all, summarize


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


@dataclass(frozen=True)
class ProviderTarget:
    provider: str
    model: str
    label: str | None = None
    temperature: float | None = None
    max_tokens: int | None = None

    @property
    def target_id(self) -> str:
        return self.label or f"{self.provider}:{self.model}"


_CONFIG = {
    "openai": ("OPENAI_API_KEY", "https://api.openai.com/v1/chat/completions"),
    "anthropic": ("ANTHROPIC_API_KEY", "https://api.anthropic.com/v1/messages"),
    "gemini": (
        "GEMINI_API_KEY",
        "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
    ),
}
_RETRYABLE_STATUS = {429, 500, 502, 503, 504}
DEFAULT_ANTHROPIC_MAX_TOKENS = 1024


def parse_provider_target(spec: str | tuple[str, str] | ProviderTarget) -> ProviderTarget:
    if isinstance(spec, ProviderTarget):
        return spec
    if isinstance(spec, tuple) and len(spec) == 2:
        provider, model = spec
        return ProviderTarget(str(provider).strip(), str(model).strip())
    if isinstance(spec, str):
        provider, sep, model = spec.partition(":")
        provider = provider.strip()
        model = model.strip()
        if not sep or not provider or not model:
            raise ValueError(f"Invalid target specification {spec!r}; expected 'provider:model'")
        if provider not in _CONFIG:
            raise ProviderError(f"Unsupported provider: {provider}")
        return ProviderTarget(provider, model)
    raise ValueError(f"Unsupported target specification: {spec!r}")


def _validate_max_tokens(max_tokens: int | None) -> int | None:
    if max_tokens is None:
        return None
    if isinstance(max_tokens, bool) or not isinstance(max_tokens, int) or max_tokens < 1:
        raise ValueError("max_tokens must be a positive integer")
    return max_tokens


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
                if not part.get("thought")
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
    max_tokens: int | None = None,
    api_key: str | None = None,
    cancel_event: threading.Event | None = None,
) -> tuple[str, int | None, int | None, int]:
    if provider not in _CONFIG:
        raise ProviderError(f"Unsupported provider: {provider}")
    if not isinstance(model, str) or not model.strip():
        raise ValueError("model must be a non-empty string")
    model = model.strip()
    if ".." in model or "/" in model or "\\" in model or any(ch.isspace() for ch in model):
        raise ValueError("model contains invalid path or whitespace characters")
    validated_max_tokens = _validate_max_tokens(max_tokens)
    env_name, endpoint = _CONFIG[provider]
    key = api_key.strip() if isinstance(api_key, str) else os.environ.get(env_name)
    if not key:
        raise ProviderError(f"Missing API key: set the {env_name} environment variable or pass api_key")

    if provider == "openai":
        url = endpoint
        headers = {"Authorization": f"Bearer {key}"}
        body: dict[str, Any] = {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": temperature,
        }
        if validated_max_tokens is not None:
            body["max_tokens"] = validated_max_tokens
    elif provider == "anthropic":
        url = endpoint
        headers = {"x-api-key": key, "anthropic-version": "2023-06-01"}
        body = {
            "model": model,
            "max_tokens": DEFAULT_ANTHROPIC_MAX_TOKENS if validated_max_tokens is None else validated_max_tokens,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": temperature,
        }
    else:
        encoded_model = urllib.parse.quote(model, safe="-_")
        url = endpoint.format(model=encoded_model)
        headers = {"x-goog-api-key": key}
        gen_config: dict[str, Any] = {"temperature": temperature}
        if validated_max_tokens is not None:
            gen_config["maxOutputTokens"] = validated_max_tokens
        body = {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": gen_config}

    request = urllib.request.Request(
        url, data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers}, method="POST",
    )
    started = time.perf_counter()
    max_response_bytes = 2 * 1024 * 1024
    for attempt in range(max_attempts):
        if cancel_event is not None and cancel_event.is_set():
            raise ProviderError(f"{provider} request cancelled")
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                try:
                    raw = response.read(max_response_bytes + 1)
                except TypeError:
                    raw = response.read()
                if len(raw) > max_response_bytes:
                    raise ProviderError(f"{provider} response exceeded {max_response_bytes} bytes")
                try:
                    payload = json.loads(raw.decode("utf-8"))
                except UnicodeDecodeError as exc:
                    raise ProviderError(f"{provider} returned invalid UTF-8 response") from exc
            latency = round((time.perf_counter() - started) * 1000)
            output, input_tokens, output_tokens = _decode_response(provider, payload)
            return output, input_tokens, output_tokens, latency
        except urllib.error.HTTPError as exc:
            try:
                detail = exc.read(2048).decode("utf-8", errors="replace")
                if exc.code not in _RETRYABLE_STATUS or attempt + 1 >= max_attempts:
                    raise ProviderError(f"{provider} API returned HTTP {exc.code}: {detail}") from exc
                delay = _retry_after(exc.headers.get("Retry-After")) if exc.headers else None
            finally:
                exc.close()
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            if attempt + 1 >= max_attempts:
                raise ProviderError(f"{provider} request failed after {max_attempts} attempts: {exc}") from exc
            delay = None
        except json.JSONDecodeError as exc:
            raise ProviderError(f"{provider} returned invalid JSON: {exc.msg}") from exc

        if delay is None:
            delay = retry_backoff * (2 ** attempt) + random.uniform(0, retry_backoff * 0.1)
        sleep_seconds = min(delay, 30.0)
        if cancel_event is not None:
            if cancel_event.wait(sleep_seconds):
                raise ProviderError(f"{provider} request cancelled")
        else:
            time.sleep(sleep_seconds)

    raise ProviderError(f"{provider} request failed after {max_attempts} attempts")


def generate_outputs(
    cases: list[TestCase],
    provider: str,
    model: str,
    temperature: float = 0.0,
    timeout: float = 60.0,
    max_attempts: int = 3,
    retry_backoff: float = 1.0,
    max_tokens: int | None = None,
    api_key: str | None = None,
    cancel_event: threading.Event | None = None,
) -> list[GenerationRecord]:
    if isinstance(temperature, bool) or not isinstance(temperature, (int, float)) or not math.isfinite(temperature) or not 0 <= temperature <= 2:
        raise ValueError("temperature must be a finite number between 0 and 2")
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("timeout must be a finite number greater than zero")
    if isinstance(max_attempts, bool) or not isinstance(max_attempts, int) or not 1 <= max_attempts <= 10:
        raise ValueError("max_attempts must be an integer between 1 and 10")
    if isinstance(retry_backoff, bool) or not isinstance(retry_backoff, (int, float)) or not math.isfinite(retry_backoff) or retry_backoff < 0:
        raise ValueError("retry_backoff must be a finite non-negative number")
    validated_max_tokens = _validate_max_tokens(max_tokens)

    records = []
    for case in cases:
        if cancel_event is not None and cancel_event.is_set():
            raise ProviderError(f"{provider} generation cancelled")
        output, input_tokens, output_tokens, latency = _request(
            provider, model, case.prompt, float(temperature), float(timeout),
            max_attempts=max_attempts, retry_backoff=float(retry_backoff),
            max_tokens=validated_max_tokens,
            api_key=api_key,
            cancel_event=cancel_event,
        )
        records.append(GenerationRecord(
            case.id, provider, model, output, latency, input_tokens, output_tokens
        ))
    return records


def compare_providers(
    cases: list[TestCase],
    targets: Sequence[ProviderTarget | tuple[str, str] | str],
    *,
    temperature: float = 0.0,
    timeout: float = 60.0,
    max_attempts: int = 3,
    retry_backoff: float = 1.0,
    max_tokens: int | None = None,
    runner: Callable[..., list[GenerationRecord]] | None = None,
    continue_on_error: bool = False,
) -> dict[str, Any]:
    """Run multiple provider/model targets over the same test cases and rank outcomes."""
    parsed_targets = [parse_provider_target(item) for item in targets]
    if not parsed_targets:
        raise ValueError("At least one provider target is required")
    target_ids = [item.target_id for item in parsed_targets]
    if len(set(target_ids)) != len(target_ids):
        raise ValueError("Provider targets must have unique identifiers or labels")

    active_runner = runner or generate_outputs
    target_reports: list[dict[str, Any]] = []
    case_outcomes: dict[str, dict[str, Any]] = {case.id: {} for case in cases}

    for target in parsed_targets:
        target_temp = temperature if target.temperature is None else target.temperature
        target_max_tokens = max_tokens if target.max_tokens is None else target.max_tokens
        try:
            records = active_runner(
                cases,
                target.provider,
                target.model,
                temperature=target_temp,
                timeout=timeout,
                max_attempts=max_attempts,
                retry_backoff=retry_backoff,
                max_tokens=target_max_tokens,
            )
            outputs = {record.id: record.output for record in records}
            records_by_id = {record.id: record for record in records}
            eval_results = evaluate_all(cases, outputs)
            summary = summarize(eval_results)
            latencies = [record.latency_ms for record in records]
            total_latency = sum(latencies)
            avg_latency = round(total_latency / len(latencies), 2) if latencies else 0.0
            in_tokens = [r.input_tokens for r in records if r.input_tokens is not None]
            out_tokens = [r.output_tokens for r in records if r.output_tokens is not None]

            for eval_res in eval_results:
                rec = records_by_id.get(eval_res.id)
                case_outcomes[eval_res.id][target.target_id] = {
                    "passed": eval_res.passed,
                    "failures": list(eval_res.failures),
                    "latency_ms": rec.latency_ms if rec else None,
                }

            target_reports.append({
                "target_id": target.target_id,
                "provider": target.provider,
                "model": target.model,
                "status": "ok",
                "error": None,
                "summary": summary,
                "avg_latency_ms": avg_latency,
                "total_latency_ms": total_latency,
                "total_input_tokens": sum(in_tokens) if in_tokens else None,
                "total_output_tokens": sum(out_tokens) if out_tokens else None,
                "results": [item.to_dict() for item in eval_results],
            })
        except (ProviderError, ValueError, OSError) as exc:
            if not continue_on_error:
                raise
            for case in cases:
                case_outcomes[case.id][target.target_id] = {
                    "passed": False,
                    "failures": [str(exc)],
                    "latency_ms": None,
                }
            target_reports.append({
                "target_id": target.target_id,
                "provider": target.provider,
                "model": target.model,
                "status": "error",
                "error": str(exc),
                "summary": summarize([]),
                "avg_latency_ms": None,
                "total_latency_ms": None,
                "total_input_tokens": None,
                "total_output_tokens": None,
                "results": [],
            })

    successful = [item for item in target_reports if item["status"] == "ok"]
    ranking = sorted(
        [
            {
                "target_id": item["target_id"],
                "provider": item["provider"],
                "model": item["model"],
                "pass_rate": item["summary"]["pass_rate"],
                "passed": item["summary"]["passed"],
                "total": item["summary"]["total"],
                "avg_latency_ms": item["avg_latency_ms"],
            }
            for item in successful
        ],
        key=lambda item: (-float(item["pass_rate"]), float(item["avg_latency_ms"] or 0.0), item["target_id"]),
    )

    return {
        "total_cases": len(cases),
        "best_target": ranking[0]["target_id"] if ranking else None,
        "ranking": ranking,
        "targets": target_reports,
        "per_case": [
            {"id": case.id, "outcomes": case_outcomes[case.id]}
            for case in cases
        ],
    }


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
