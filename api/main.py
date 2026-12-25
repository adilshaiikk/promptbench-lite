"""Small authenticated HTTP API for PromptBench Lite provider generation."""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import inspect
import os
import threading
import time
from collections import defaultdict
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from promptbench.core import TestCase
from promptbench.providers import ProviderError, generate_outputs

app = FastAPI(
    title="PromptBench Lite API",
    version="1.0.0",
    docs_url=None,
    redoc_url=None,
)

_allowed_origins = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ALLOWED_ORIGINS",
        "https://promptbench-lite.amplify.app,http://localhost:5173",
    ).split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


_rate_lock = threading.Lock()
_rate_buckets: dict[str, list[float]] = defaultdict(list)
_generate_semaphore = asyncio.Semaphore(int(os.getenv("PROMPTBENCH_MAX_CONCURRENCY", "4")))


def _check_rate_limit(request: Request, authorization: str | None) -> None:
    max_requests = int(os.getenv("PROMPTBENCH_RATE_LIMIT_MAX", "30"))
    window_seconds = float(os.getenv("PROMPTBENCH_RATE_LIMIT_WINDOW", "60"))
    client_ip = request.client.host if request.client else "unknown"
    token_digest = hashlib.sha256((authorization or "").encode("utf-8")).hexdigest()[:12]
    bucket_key = f"{client_ip}:{token_digest}"
    now = time.monotonic()
    cutoff = now - window_seconds
    with _rate_lock:
        timestamps = [ts for ts in _rate_buckets[bucket_key] if ts > cutoff]
        if len(timestamps) >= max_requests:
            _rate_buckets[bucket_key] = timestamps
            raise HTTPException(status_code=429, detail="Rate limit exceeded. Try again later.")
        timestamps.append(now)
        _rate_buckets[bucket_key] = timestamps


def require_access_token(
    request: Request,
    authorization: Annotated[str | None, Header()] = None,
) -> None:
    expected = os.getenv("PROMPTBENCH_ACCESS_TOKEN", "")
    if not expected:
        raise HTTPException(status_code=503, detail="API access is not configured")
    scheme, _, supplied = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not supplied or not hmac.compare_digest(supplied, expected):
        raise HTTPException(status_code=401, detail="Invalid or missing API access token")
    _check_rate_limit(request, authorization)


NonEmptyId = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
PromptText = Annotated[str, StringConstraints(min_length=1, max_length=20000)]
ModelName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=120, pattern=r"^[A-Za-z0-9._-]+$"),
]


class GenerateCase(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: NonEmptyId
    prompt: PromptText


class GenerateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    cases: list[GenerateCase] = Field(min_length=1, max_length=10)
    model: ModelName = Field(default="gemini-2.5-flash")
    temperature: float = Field(default=0.0, ge=0.0, le=2.0)
    max_tokens: int = Field(default=1024, ge=1, le=8192)

    @field_validator("model")
    @classmethod
    def validate_model_no_traversal(cls, value: str) -> str:
        if ".." in value:
            raise ValueError("Invalid model identifier")
        return value


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "promptbench-lite-api"}


@app.post("/v1/generate", dependencies=[Depends(require_access_token)])
async def generate(request: GenerateRequest) -> dict:
    ids = [case.id for case in request.cases]
    if len(ids) != len(set(ids)):
        raise HTTPException(status_code=422, detail="Case IDs must be unique")
    cases = [TestCase(item.id, item.prompt, {}) for item in request.cases]
    try:
        extra_kwargs = {"max_tokens": request.max_tokens} if "max_tokens" in inspect.signature(generate_outputs).parameters else {}
        async with _generate_semaphore:
            records = await asyncio.wait_for(
                run_in_threadpool(
                    generate_outputs,
                    cases,
                    "gemini",
                    request.model,
                    request.temperature,
                    45.0,
                    2,
                    **extra_kwargs,
                ),
                timeout=60.0,
            )
    except asyncio.TimeoutError:
        raise HTTPException(status_code=504, detail="Generation request timed out.")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except ProviderError:
        # Provider exceptions can contain upstream response text; do not expose it.
        raise HTTPException(status_code=502, detail="Gemini generation failed. Check server configuration and provider status.")
    return {"records": [record.to_dict() for record in records]}
