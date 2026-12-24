import json

import pytest

from promptbench.cli import main as cli_main
from promptbench.core import DataError
from promptbench.rag import (
    DocumentChunk,
    RAGCase,
    TfidfRetriever,
    chunk_text,
    context_recall,
    evaluate_rag,
    evaluate_rag_case,
    faithfulness_score,
    load_rag_cases,
    mean_reciprocal_rank,
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
    retrieval_precision,
    summarize_rag,
)


def test_chunk_text_splits_with_overlap_and_validates_args():
    words = " ".join(f"w{i}" for i in range(10))
    chunks = chunk_text(words, source="doc.txt", chunk_size=4, overlap=1)
    assert [c.chunk_id for c in chunks] == ["doc.txt#chunk-0", "doc.txt#chunk-1", "doc.txt#chunk-2"]
    assert chunks[0].text == "w0 w1 w2 w3"
    assert chunks[1].text == "w3 w4 w5 w6"
    assert chunks[2].text == "w6 w7 w8 w9"
    assert chunk_text("   ", "empty.txt") == []

    with pytest.raises(ValueError, match="chunk_size"):
        chunk_text("hello", "a.txt", chunk_size=0)
    with pytest.raises(ValueError, match="overlap"):
        chunk_text("hello", "a.txt", chunk_size=5, overlap=5)
    with pytest.raises(ValueError, match="overlap"):
        chunk_text("hello", "a.txt", chunk_size=5, overlap=-1)


def test_tfidf_retriever_ranks_relevant_document_first(tmp_path):
    (tmp_path / "policy.txt").write_text(
        "Customers may request a full refund within 30 days of purchase.", encoding="utf-8"
    )
    (tmp_path / "arch.md").write_text(
        "The API gateway routes requests to the authentication service.", encoding="utf-8"
    )
    retriever = TfidfRetriever()
    assert retriever.add_documents(tmp_path) == 2

    hits = retriever.retrieve("What is the refund policy?", top_k=2)
    assert len(hits) == 2
    assert hits[0][0].source == "policy.txt"
    assert hits[0][1] > hits[1][1]
    assert retriever.retrieve("", top_k=2) == []

    with pytest.raises(ValueError, match="top_k"):
        retriever.retrieve("refund", top_k=0)


def test_ir_metrics_precision_recall_and_mrr():
    retrieved = ["d3", "d1", "d2", "d4"]
    relevant = ["d1", "d4"]

    assert precision_at_k(retrieved, relevant, k=1) == 0.0
    assert precision_at_k(retrieved, relevant, k=2) == 0.5
    assert precision_at_k([], relevant, k=3) == 0.0

    assert recall_at_k(retrieved, relevant, k=2) == 0.5
    assert recall_at_k(retrieved, relevant, k=4) == 1.0
    assert recall_at_k(retrieved, [], k=2) == 0.0

    assert reciprocal_rank(retrieved, relevant) == 0.5
    assert reciprocal_rank(["d9", "d8"], relevant) == 0.0
    assert mean_reciprocal_rank([(retrieved, relevant), (["d1", "d2"], ["d1"]), (["d9"], ["d1"])]) == 0.5
    assert mean_reciprocal_rank([]) == 0.0


def test_keyword_precision_context_recall_and_faithfulness():
    chunks = [
        DocumentChunk("c1", "policy.txt", "Full refunds are issued within 30 days of purchase."),
        DocumentChunk("c2", "faq.txt", "Contact support via email for billing questions."),
    ]
    assert retrieval_precision(chunks, ["refunds", "billing"]) == 1.0
    assert retrieval_precision(chunks, ["refunds"]) == 0.5
    assert retrieval_precision([], ["refunds"]) == 0.0

    assert context_recall(chunks, ["refunds within 30 days", "quantum teleportation"]) == 0.5
    assert faithfulness_score("Full refunds are issued within 30 days.", chunks) == 1.0
    assert faithfulness_score("Free cryptocurrency rewards after 365 days.", chunks) < 0.3
    assert faithfulness_score("", chunks) == 0.0
    assert faithfulness_score("Answer", []) == 0.0


def test_evaluate_rag_case_and_summary():
    retriever = TfidfRetriever()
    retriever.add_raw_document("policy.txt", "Customers may request a full refund within 30 days of purchase.")
    retriever.add_raw_document("arch.txt", "The API gateway routes requests to authentication.")

    case = RAGCase(
        id="rag-1",
        question="What is the refund policy?",
        relevant_chunk_ids=("policy.txt#chunk-0",),
        expected_keywords=("refund", "30 days"),
        expected_facts=("full refund within 30 days",),
    )
    faithful = evaluate_rag_case(case, retriever, top_k=1)
    assert faithful.precision_at_k == 1.0
    assert faithful.recall_at_k == 1.0
    assert faithful.reciprocal_rank == 1.0
    assert faithful.faithfulness == 1.0
    assert faithful.is_faithful is True

    hallucinated = evaluate_rag(
        [case],
        retriever,
        answers={"rag-1": "Get a bitcoin bonus after 999 days."},
        top_k=1,
        faithfulness_threshold=0.6,
    )
    assert hallucinated[0].is_faithful is False
    summary = summarize_rag(hallucinated)
    assert summary["total"] == 1
    assert summary["faithful_count"] == 0
    assert summary["mrr"] == 1.0


def test_load_rag_cases_and_cli_rag_command(tmp_path, capsys):
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir()
    (docs_dir / "policy.txt").write_text("Full refunds are processed within 30 days.", encoding="utf-8")
    cases_path = tmp_path / "rag_cases.jsonl"
    cases_path.write_text(
        json.dumps({
            "id": "q1",
            "question": "How long do refunds take?",
            "relevant_chunk_ids": ["policy.txt#chunk-0"],
            "expected_keywords": ["refunds", "30 days"],
        }) + "\n",
        encoding="utf-8",
    )
    loaded = load_rag_cases(cases_path)
    assert len(loaded) == 1 and loaded[0].id == "q1"

    report_path = tmp_path / "rag_report.json"
    exit_code = cli_main(["rag", str(cases_path), "--docs", str(docs_dir), "--top-k", "1", "--report", str(report_path)])
    assert exit_code == 0
    payload = json.loads(report_path.read_text(encoding="utf-8"))
    assert payload["summary"]["faithful_count"] == 1
    assert payload["summary"]["avg_precision_at_k"] == 1.0

    bad_answers = tmp_path / "bad_answers.jsonl"
    bad_answers.write_text(json.dumps({"id": "q1", "output": "Cryptocurrency airdrop tomorrow."}) + "\n", encoding="utf-8")
    fail_code = cli_main(["rag", str(cases_path), "--docs", str(docs_dir), "--answers", str(bad_answers), "--top-k", "1"])
    assert fail_code == 1

    bad_cases = tmp_path / "bad.jsonl"
    bad_cases.write_text('{"id":"q1","question":"A"}\n{"id":"q1","question":"B"}\n', encoding="utf-8")
    with pytest.raises(DataError, match="Duplicate RAG case id"):
        load_rag_cases(bad_cases)
