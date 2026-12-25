from __future__ import annotations

import os
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from api.main import _rate_buckets, app
from promptbench.core import DataError, EvaluationResult, TestCase, compare_results, load_cases
from promptbench.providers import generate_outputs
from promptbench.rag import (
    DocumentChunk,
    RAGCase,
    TfidfRetriever,
    context_recall,
    evaluate_rag,
    precision_at_k,
    retrieval_precision,
)
from promptbench.regression import evaluate_regression


def test_generate_outputs_explicit_api_key_does_not_mutate_environ():
    os.environ.pop("OPENAI_API_KEY", None)
    cases = [TestCase("c1", "Say hi", {})]
    with patch("promptbench.providers._request", return_value=("hi", 1, 1, 5)) as mock_req:
        records = generate_outputs(cases, "openai", "gpt-4o-mini", api_key="sk-session-123")
    assert len(records) == 1
    assert "OPENAI_API_KEY" not in os.environ
    assert mock_req.call_args.kwargs["api_key"] == "sk-session-123"


def test_api_validation_and_rate_limiting(monkeypatch):
    monkeypatch.setenv("PROMPTBENCH_ACCESS_TOKEN", "secret-token")
    monkeypatch.setenv("PROMPTBENCH_RATE_LIMIT_MAX", "2")
    monkeypatch.setenv("PROMPTBENCH_RATE_LIMIT_WINDOW", "60")
    _rate_buckets.clear()
    client = TestClient(app)
    headers = {"Authorization": "Bearer secret-token"}

    # Invalid model returns 422, not 500
    resp = client.post(
        "/v1/generate",
        headers=headers,
        json={"cases": [{"id": "c1", "prompt": "hi"}], "model": "bad/model..name"},
    )
    assert resp.status_code == 422

    # max_tokens over cap returns 422
    resp2 = client.post(
        "/v1/generate",
        headers=headers,
        json={"cases": [{"id": "c1", "prompt": "hi"}], "max_tokens": 99999},
    )
    assert resp2.status_code == 422

    # Rate limit triggers 429 on 3rd request
    _rate_buckets.clear()
    with patch("api.main.generate_outputs", return_value=[]):
        assert client.post("/v1/generate", headers=headers, json={"cases": [{"id": "c1", "prompt": "hi"}]}).status_code == 200
        assert client.post("/v1/generate", headers=headers, json={"cases": [{"id": "c1", "prompt": "hi"}]}).status_code == 200
        assert client.post("/v1/generate", headers=headers, json={"cases": [{"id": "c1", "prompt": "hi"}]}).status_code == 429


def test_rag_no_fabricated_scores_and_excludes_zero_sim():
    retriever = TfidfRetriever()
    retriever.add_chunks([DocumentChunk("d1", "c1", "python programming language")])
    # Unrelated query should not return 0.0-similarity padding chunks
    assert retriever.retrieve("quantum entanglement", top_k=3) == []

    # Empty expected_keywords / expected_facts return None instead of 1.0
    assert retrieval_precision([DocumentChunk("d1", "c1", "text")], []) is None
    assert context_recall([DocumentChunk("d1", "c1", "text")], []) is None

    # precision_at_k deduplicates repeated IDs
    assert precision_at_k(["c1", "c1", "c2"], ["c1"], k=3) == 0.5

    # evaluate_rag does not fabricate faithfulness=1.0 when answers omits case ID
    case = RAGCase(id="r1", question="What is python?")
    results = evaluate_rag([case], retriever, answers={})
    assert results[0].faithfulness is None
    assert results[0].is_faithful is False


def test_empty_datasets_and_duplicate_ids_rejected(tmp_path: Path):
    empty_jsonl = tmp_path / "empty.jsonl"
    empty_jsonl.write_text("\n\n", encoding="utf-8")
    with pytest.raises(DataError):
        load_cases(empty_jsonl)

    bom_jsonl = tmp_path / "bom.jsonl"
    bom_jsonl.write_text('\ufeff{"id": "b1", "prompt": "hello"}\n', encoding="utf-8")
    loaded = load_cases(bom_jsonl)
    assert loaded[0].id == "b1"

    bool_jsonl = tmp_path / "bool.jsonl"
    bool_jsonl.write_text('{"id": "b2", "prompt": "hello", "minChars": true}\n', encoding="utf-8")
    with pytest.raises(DataError):
        load_cases(bool_jsonl)

    with pytest.raises(ValueError):
        evaluate_regression([], [])

    r1 = EvaluationResult("c1", True, (), "ok")
    with pytest.raises(DataError):
        compare_results([r1, r1], [r1])
