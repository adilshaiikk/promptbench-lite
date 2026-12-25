#!/usr/bin/env python3
"""Live smoke checks for PromptBench Lite deployments.

Public health and unauthenticated 401 checks are read-only/cost-free. When
``PROMPTBENCH_ACCESS_TOKEN`` is set with ``--api-url``, the authenticated
``POST /v1/generate`` check sends a minimal generation request (``max_tokens=8``)
that can consume Gemini API quota (not entirely cost-free). Bearer tokens are
read from the environment and never logged. Rate-limit probing
(``--check-rate-limit``) is opt-in and uses invalid payloads (``{}``).
"""
from __future__ import annotations

import argparse
import http.client
import json
import math
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Any


def _normalize_base_url(url: str) -> str:
    cleaned = url.strip().rstrip("/")
    try:
        parsed = urllib.parse.urlsplit(cleaned)
    except ValueError as exc:
        raise ValueError(f"Invalid URL: {exc}") from None
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("Invalid URL (embedded credentials are not allowed)")
    if parsed.scheme not in {"http", "https"} or not parsed.netloc or not parsed.hostname:
        raise ValueError(f"Invalid URL (expected http:// or https:// with a valid hostname): {url!r}")
    if parsed.query or parsed.fragment or "?" in cleaned or "#" in cleaned:
        raise ValueError(f"Invalid URL (query strings and fragments are not allowed): {url!r}")
    try:
        port = parsed.port
    except ValueError as exc:
        raise ValueError(f"Invalid URL (invalid port): {exc}") from None
    if port is not None and not (1 <= port <= 65535):
        raise ValueError("Invalid URL (port must be between 1 and 65535)")
    return cleaned


def _request(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    payload: dict[str, Any] | None = None,
    timeout: float = 15.0,
) -> tuple[int, str]:
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError(f"Invalid timeout (must be finite and positive): {timeout!r}")
    req_headers = dict(headers or {})
    data: bytes | None = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        req_headers.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = getattr(resp, "status", None)
            if status is None:
                status = resp.getcode()
            raw = resp.read()
            body = raw.decode("utf-8", errors="replace") if isinstance(raw, (bytes, bytearray)) else str(raw)
            return int(status), body
    except urllib.error.HTTPError as exc:
        raw: bytes | str = b""
        if hasattr(exc, "read"):
            try:
                raw = exc.read()
            except (http.client.HTTPException, TimeoutError, OSError):
                raw = b""
        body = raw.decode("utf-8", errors="replace") if isinstance(raw, (bytes, bytearray)) else str(raw)
        return int(exc.code), body
    except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError) as exc:
        raise RuntimeError(f"Request failed for {method} {url}: {exc}") from exc


def check_streamlit(base_url: str, *, timeout: float = 15.0) -> list[str]:
    base = _normalize_base_url(base_url)
    health_url = f"{base}/_stcore/health"
    status, _ = _request(health_url, method="GET", timeout=timeout)
    if status != 200:
        raise RuntimeError(f"Streamlit health check failed at {health_url}: expected 200, got {status}")
    return [f"PASS Streamlit GET /_stcore/health -> {status}"]


def check_fastapi(
    base_url: str,
    *,
    access_token: str | None = None,
    timeout: float = 15.0,
    check_rate_limit: bool = False,
    rate_limit_attempts: int = 35,
) -> list[str]:
    base = _normalize_base_url(base_url)
    token = (access_token or "").strip() or None
    if check_rate_limit and rate_limit_attempts <= 0:
        raise ValueError(f"Invalid rate_limit_attempts (must be positive): {rate_limit_attempts!r}")
    results: list[str] = []

    health_url = f"{base}/health"
    status, body = _request(health_url, method="GET", timeout=timeout)
    if status != 200:
        raise RuntimeError(f"FastAPI health check failed at {health_url}: expected 200, got {status}")
    if body.strip():
        try:
            parsed = json.loads(body)
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"FastAPI /health returned invalid JSON: {exc}") from exc
        if isinstance(parsed, dict) and "status" in parsed and parsed["status"] != "ok":
            raise RuntimeError(f"FastAPI /health unexpected status field: {parsed['status']!r}")
    results.append(f"PASS FastAPI GET /health -> {status}")

    generate_url = f"{base}/v1/generate"
    unauth_status, _ = _request(
        generate_url,
        method="POST",
        payload={"cases": [{"id": "smoke-unauth", "prompt": "ping"}]},
        timeout=timeout,
    )
    if unauth_status != 401:
        raise RuntimeError(
            f"FastAPI unauthenticated check failed at {generate_url}: expected 401, got {unauth_status}"
        )
    results.append(f"PASS FastAPI POST /v1/generate (unauth) -> {unauth_status}")

    if not token:
        if check_rate_limit:
            raise RuntimeError("PROMPTBENCH_ACCESS_TOKEN must be set when --check-rate-limit is enabled")
        results.append(
            "SKIP FastAPI POST /v1/generate (422 invalid payload, 200 auth) -> PROMPTBENCH_ACCESS_TOKEN not set"
        )
        return results

    auth_headers = {"Authorization": f"Bearer {token}"}

    invalid_status, _ = _request(
        generate_url,
        method="POST",
        headers=auth_headers,
        payload={},
        timeout=timeout,
    )
    if invalid_status != 422:
        raise RuntimeError(
            f"FastAPI invalid-payload check failed at {generate_url}: expected 422, got {invalid_status}"
        )
    results.append(f"PASS FastAPI POST /v1/generate (invalid payload) -> {invalid_status}")

    ok_status, ok_body = _request(
        generate_url,
        method="POST",
        headers=auth_headers,
        payload={
            "cases": [{"id": "smoke-1", "prompt": "Reply with OK."}],
            "max_tokens": 8,
            "temperature": 0.0,
        },
        timeout=timeout,
    )
    if ok_status != 200:
        raise RuntimeError(
            f"FastAPI authenticated generate check failed at {generate_url}: expected 200, got {ok_status}"
        )
    try:
        ok_data = json.loads(ok_body)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"FastAPI /v1/generate returned invalid JSON: {exc}") from exc
    if not isinstance(ok_data, dict) or not isinstance(ok_data.get("records"), list):
        raise RuntimeError("FastAPI /v1/generate response missing 'records' list")
    results.append(f"PASS FastAPI POST /v1/generate (auth) -> {ok_status}")

    if check_rate_limit:
        hit_429 = False
        for attempt in range(1, rate_limit_attempts + 1):
            rl_status, _ = _request(
                generate_url,
                method="POST",
                headers=auth_headers,
                payload={},
                timeout=timeout,
            )
            if rl_status == 429:
                hit_429 = True
                results.append(f"PASS FastAPI POST /v1/generate (rate limit) -> 429 on attempt {attempt}")
                break
            if rl_status != 422:
                raise RuntimeError(
                    f"FastAPI rate-limit check failed at {generate_url}: expected 422 or 429, got {rl_status}"
                )
        if not hit_429:
            raise RuntimeError(
                f"FastAPI rate-limit check failed: did not observe 429 within {rate_limit_attempts} attempts"
            )

    return results


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Run live smoke checks for PromptBench Lite Streamlit and/or FastAPI services. "
            "Authenticated POST /v1/generate checks (when PROMPTBENCH_ACCESS_TOKEN is set) "
            "can consume Gemini API quota."
        )
    )
    parser.add_argument(
        "--streamlit-url",
        default="",
        help="Base URL of the Streamlit service (checks GET /_stcore/health).",
    )
    parser.add_argument(
        "--api-url",
        default="",
        help=(
            "Base URL of the FastAPI service (checks GET /health and POST /v1/generate; "
            "authenticated check requires PROMPTBENCH_ACCESS_TOKEN and can consume Gemini API quota)."
        ),
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=15.0,
        help="HTTP request timeout in seconds (default: 15.0).",
    )
    parser.add_argument(
        "--check-rate-limit",
        action="store_true",
        help="Optionally verify HTTP 429 rate limiting on POST /v1/generate (requires PROMPTBENCH_ACCESS_TOKEN).",
    )
    parser.add_argument(
        "--rate-limit-attempts",
        type=int,
        default=35,
        help="Maximum requests to send when --check-rate-limit is enabled (default: 35).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    streamlit_url = (args.streamlit_url or "").strip()
    api_url = (args.api_url or "").strip()

    if not streamlit_url and not api_url:
        print("Error: at least one of --streamlit-url or --api-url must be provided.", file=sys.stderr)
        return 2

    if not math.isfinite(args.timeout) or args.timeout <= 0:
        print("Error: --timeout must be a finite positive number.", file=sys.stderr)
        return 2

    if args.rate_limit_attempts <= 0:
        print("Error: --rate-limit-attempts must be positive.", file=sys.stderr)
        return 2

    access_token = os.getenv("PROMPTBENCH_ACCESS_TOKEN", "").strip() or None
    all_results: list[str] = []

    try:
        if streamlit_url:
            all_results.extend(check_streamlit(streamlit_url, timeout=args.timeout))
        if api_url:
            all_results.extend(
                check_fastapi(
                    api_url,
                    access_token=access_token,
                    timeout=args.timeout,
                    check_rate_limit=args.check_rate_limit,
                    rate_limit_attempts=args.rate_limit_attempts,
                )
            )
    except ValueError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2
    except RuntimeError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1

    for line in all_results:
        print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
