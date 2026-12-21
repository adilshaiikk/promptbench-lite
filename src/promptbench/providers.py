"""Standard-library adapters for OpenAI, Anthropic, and Gemini APIs."""
from __future__ import annotations
import json, os, time, urllib.error, urllib.request
from dataclasses import asdict, dataclass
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
    "gemini": ("GEMINI_API_KEY", "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"),
}

def _request(provider: str, model: str, prompt: str, temperature: float, timeout: float):
    if provider not in _CONFIG:
        raise ProviderError(f"Unsupported provider: {provider}")
    env_name, endpoint = _CONFIG[provider]
    key = os.environ.get(env_name)
    if not key:
        raise ProviderError(f"Missing API key: set the {env_name} environment variable")
    if provider == "openai":
        url, headers = endpoint, {"Authorization": f"Bearer {key}"}
        body = {"model": model, "messages": [{"role":"user","content":prompt}], "temperature":temperature}
    elif provider == "anthropic":
        url, headers = endpoint, {"x-api-key":key,"anthropic-version":"2023-06-01"}
        body = {"model":model,"max_tokens":1024,"messages":[{"role":"user","content":prompt}],"temperature":temperature}
    else:
        url, headers = endpoint.format(model=model)+"?key="+key, {}
        body = {"contents":[{"parts":[{"text":prompt}]}],"generationConfig":{"temperature":temperature}}
    request = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type":"application/json",**headers}, method="POST")
    started=time.perf_counter()
    try:
        with urllib.request.urlopen(request,timeout=timeout) as response:
            payload=json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail=exc.read(2048).decode("utf-8",errors="replace")
        raise ProviderError(f"{provider} API returned HTTP {exc.code}: {detail}") from exc
    except (urllib.error.URLError,TimeoutError,json.JSONDecodeError,OSError) as exc:
        raise ProviderError(f"{provider} request failed: {exc}") from exc
    latency=round((time.perf_counter()-started)*1000)
    try:
        if provider=="openai":
            output=payload["choices"][0]["message"]["content"]; usage=payload.get("usage",{})
            inp,out=usage.get("prompt_tokens"),usage.get("completion_tokens")
        elif provider=="anthropic":
            output="".join(p.get("text","") for p in payload["content"] if p.get("type")=="text"); usage=payload.get("usage",{})
            inp,out=usage.get("input_tokens"),usage.get("output_tokens")
        else:
            output="".join(p.get("text","") for p in payload["candidates"][0]["content"]["parts"]); usage=payload.get("usageMetadata",{})
            inp,out=usage.get("promptTokenCount"),usage.get("candidatesTokenCount")
    except (KeyError,IndexError,TypeError) as exc:
        raise ProviderError(f"{provider} returned an unexpected response shape") from exc
    if not isinstance(output,str):
        raise ProviderError(f"{provider} returned a non-text response")
    return output,inp,out,latency

def generate_outputs(cases: list[TestCase], provider: str, model: str, temperature: float=0.0, timeout: float=60.0) -> list[GenerationRecord]:
    if not 0<=temperature<=2: raise ValueError("temperature must be between 0 and 2")
    if timeout<=0: raise ValueError("timeout must be greater than zero")
    records=[]
    for case in cases:
        output,inp,out,latency=_request(provider,model,case.prompt,temperature,timeout)
        records.append(GenerationRecord(case.id,provider,model,output,latency,inp,out))
    return records

def write_generation_files(records: list[GenerationRecord], outputs_path: str, metrics_path: str|None=None) -> None:
    with open(outputs_path,"w",encoding="utf-8") as handle:
        for record in records: handle.write(json.dumps({"id":record.id,"output":record.output},ensure_ascii=False)+"\n")
    if metrics_path:
        with open(metrics_path,"w",encoding="utf-8") as handle:
            json.dump({"records":[r.to_dict() for r in records]},handle,indent=2,ensure_ascii=False); handle.write("\n")
