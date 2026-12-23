"""Small authenticated HTTP API for PromptBench Lite provider generation."""
from __future__ import annotations

import hmac
import os
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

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


def require_access_token(
    authorization: Annotated[str | None, Header()] = None,
) -> None:
    expected = os.getenv("PROMPTBENCH_ACCESS_TOKEN", "")
    if not expected:
        raise HTTPException(status_code=503, detail="API access is not configured")
    scheme, _, supplied = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not supplied or not hmac.compare_digest(supplied, expected):
        raise HTTPException(status_code=401, detail="Invalid or missing API access token")


NonEmptyId = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
PromptText = Annotated[str, StringConstraints(min_length=1, max_length=20000)]


class GenerateCase(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: NonEmptyId
    prompt: PromptText


class GenerateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    cases: list[GenerateCase] = Field(min_length=1, max_length=10)
    model: str = Field(default="gemini-2.5-flash", min_length=1, max_length=120)
    temperature: float = Field(default=0.0, ge=0.0, le=2.0)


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
        records = await run_in_threadpool(
            generate_outputs,
            cases,
            "gemini",
            request.model,
            request.temperature,
            45.0,
            2,
        )
    except ProviderError:
        # Provider exceptions can contain upstream response text; do not expose it.
        raise HTTPException(status_code=502, detail="Gemini generation failed. Check server configuration and provider status.")
    return {"records": [record.to_dict() for record in records]}
