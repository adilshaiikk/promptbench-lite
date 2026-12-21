import json
import pytest
from promptbench.core import TestCase
from promptbench.providers import GenerationRecord,ProviderError,generate_outputs,write_generation_files

def test_generate_requires_api_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY",raising=False)
    with pytest.raises(ProviderError,match="OPENAI_API_KEY"):
        generate_outputs([TestCase("a","hello",{})],"openai","model")

def test_generate_rejects_invalid_temperature():
    with pytest.raises(ValueError,match="temperature"):
        generate_outputs([],"openai","model",temperature=2.1)

def test_write_generation_files(tmp_path):
    outputs,metrics=tmp_path/"out.jsonl",tmp_path/"metrics.json"
    write_generation_files([GenerationRecord("a","openai","model","hello",123,4,5)],str(outputs),str(metrics))
    assert json.loads(outputs.read_text())=={"id":"a","output":"hello"}
    data=json.loads(metrics.read_text())
    assert data["records"][0]["latency_ms"]==123
    assert "api_key" not in metrics.read_text().lower()

def test_cli_generate_parser():
    from promptbench.cli import build_parser
    args=build_parser().parse_args(["generate","cases.jsonl","out.jsonl","--provider","gemini","--model","model"])
    assert args.provider=="gemini" and args.temperature==0.0
