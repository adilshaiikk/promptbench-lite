import json
import pytest
from promptbench.core import TestCase
from promptbench.providers import GenerationRecord
from promptbench.semantic import DataError, evaluate_semantically, load_references, summarize_semantic


def fake_generator(cases, provider, model, **kwargs):
    payload = {"correctness": 0.9, "relevance": 0.8, "completeness": 0.7,
               "groundedness": 0.6, "explanation": "Mostly supported.", "flags": ["check date"]}
    return [GenerationRecord(cases[0].id, provider, model, json.dumps(payload), 10, 20, 30)]


def test_semantic_evaluation_with_reference():
    cases = [TestCase("a", "What happened?", {})]
    results = evaluate_semantically(cases, {"a": "An answer."}, "openai", "judge",
                                    references={"a": "Source says answer."}, generator=fake_generator)
    assert results[0].groundedness == 0.6
    assert results[0].score == 0.75
    assert results[0].flags == ("check date",)


def test_semantic_evaluation_without_reference_does_not_claim_groundedness():
    results = evaluate_semantically([TestCase("a", "Q", {})], {"a": "A"}, "openai", "judge",
                                    generator=fake_generator)
    assert results[0].groundedness is None
    assert results[0].score == pytest.approx(0.8)


def test_missing_output_is_scored_zero_without_model_call():
    results = evaluate_semantically([TestCase("a", "Q", {})], {}, "openai", "judge", generator=fake_generator)
    assert results[0].score == 0 and "missing_output" in results[0].flags


def test_invalid_judge_json_fails():
    def bad(*args, **kwargs):
        return [GenerationRecord("a", "openai", "judge", "not json", 1)]
    with pytest.raises(DataError, match="invalid JSON"):
        evaluate_semantically([TestCase("a", "Q", {})], {"a": "A"}, "openai", "judge", generator=bad)


def test_reference_loader(tmp_path):
    path = tmp_path / "refs.jsonl"
    path.write_text('{"id":"a","reference":"Ground truth"}\n', encoding="utf-8")
    assert load_references(path) == {"a": "Ground truth"}
    assert summarize_semantic([])["total"] == 0



def test_semantic_evaluation_passes_retry_policy_to_generator():
    received = {}

    def recording_generator(cases, provider, model, **kwargs):
        received.update(kwargs)
        return fake_generator(cases, provider, model, **kwargs)

    evaluate_semantically(
        [TestCase("a", "Q", {})], {"a": "A"}, "openai", "judge",
        max_attempts=5, retry_backoff=2.5, generator=recording_generator,
    )
    assert received["max_attempts"] == 5
    assert received["retry_backoff"] == 2.5
