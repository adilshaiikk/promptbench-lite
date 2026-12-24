import json

import pytest

from promptbench.web_import import assess_output_coverage, output_coverage_messages, parse_case_upload, parse_output_upload


def test_imports_promptbench_json_cases_and_check_fields():
    payload = [{"id": "safe-1", "prompt": "Reset a password", "checks": {"must_contain": ["reset", "account"], "must_not_contain": ["share password"], "min_chars": 20}}]
    rows = parse_case_upload(json.dumps(payload).encode(), "cases.json")

    assert rows == [{
        "id": "safe-1",
        "prompt": "Reset a password",
        "required phrases": "reset, account",
        "forbidden phrases": "share password",
        "minimum characters": 20,
    }]


def test_imports_jsonl_and_flat_csv_rows():
    jsonl = b'{"id":"one","prompt":"First prompt"}\n{"id":"two","prompt":"Second prompt","required phrases":"ok"}\n'
    assert [row["id"] for row in parse_case_upload(jsonl, "cases.jsonl")] == ["one", "two"]

    csv_data = b"id,prompt,required phrases,forbidden phrases,minimum characters\ncase-1,Hello,hi,bad,12\n"
    row = parse_case_upload(csv_data, "cases.csv")[0]
    assert row["required phrases"] == "hi"
    assert row["forbidden phrases"] == "bad"
    assert row["minimum characters"] == 12


@pytest.mark.parametrize(
    ("content", "filename", "message"),
    [
        (b'{"cases":[{"id":"x"}]}', "cases.json", "needs both an id and a prompt"),
        (b'[{"id":null,"prompt":"Hello"}]', "cases.json", "needs both an id and a prompt"),
        (b'[{"id":"x","prompt":null}]', "cases.json", "needs both an id and a prompt"),
        (b'{"id":', "cases.jsonl", "Invalid JSON on line 1"),
        (b"id,prompt,minimum characters\nx,Prompt,-1\n", "cases.csv", "non-negative whole number"),
        (b'[]', "cases.json", "no test cases"),
        (b'[]', "cases.txt", "Use a .json"),
    ],
)
def test_rejects_invalid_dataset_uploads(content, filename, message):
    with pytest.raises(ValueError, match=message):
        parse_case_upload(content, filename)


def test_rejects_duplicate_case_ids():
    with pytest.raises(ValueError, match="must be unique"):
        parse_case_upload(b'[{"id":"same","prompt":"A"},{"id":"same","prompt":"B"}]', "cases.json")


def test_imports_cli_jsonl_and_csv_model_outputs():
    jsonl = b'{"id":"one","output":"First response"}\n{"id":"two","output":"Second response"}\n'
    assert parse_output_upload(jsonl, "outputs.jsonl") == [
        {"id": "one", "output": "First response"},
        {"id": "two", "output": "Second response"},
    ]

    csv_data = b"id,output\ncase-1,CSV response\n"
    assert parse_output_upload(csv_data, "outputs.csv") == [
        {"id": "case-1", "output": "CSV response"},
    ]


def test_imports_json_output_maps_and_response_alias():
    assert parse_output_upload(b'{"case-1":"Answer"}', "outputs.json") == [
        {"id": "case-1", "output": "Answer"},
    ]
    assert parse_output_upload(b'[{"id":"case-2","response":"Alternate field"}]', "outputs.json") == [
        {"id": "case-2", "output": "Alternate field"},
    ]


@pytest.mark.parametrize(
    ("content", "filename", "message"),
    [
        (b'[{"output":"missing id"}]', "outputs.json", "needs an id"),
        (b'[{"id":null,"output":"missing id"}]', "outputs.json", "needs an id"),
        (b'[{"id":"case-1"}]', "outputs.json", "needs an output field"),
        (b'[{"id":"case-1","output":3}]', "outputs.json", "must be text"),
        (b'[{"id":"same","output":"A"},{"id":"same","output":"B"}]', "outputs.json", "must be unique"),
        (b'[]', "outputs.json", "no responses"),
        (b'[]', "outputs.txt", "Use a .json"),
    ],
)
def test_rejects_invalid_model_output_uploads(content, filename, message):
    with pytest.raises(ValueError, match=message):
        parse_output_upload(content, filename)


def test_assesses_missing_and_unexpected_output_ids():
    coverage = assess_output_coverage(
        ["case-1", "case-2"],
        ["case-1", "extra-case"],
    )

    assert coverage == {
        "expected": 2,
        "matched": 1,
        "missing": ["case-2"],
        "unexpected": ["extra-case"],
    }


def test_formats_missing_and_unexpected_output_messages():
    coverage = assess_output_coverage(["case-1", "case-2"], ["case-1", "extra-case"])

    assert output_coverage_messages(coverage) == [
        "Missing responses for test IDs: case-2. These cases count as failed.",
        "Unused response IDs: extra-case.",
    ]
    assert output_coverage_messages(assess_output_coverage(["case-1"], ["case-1"])) == []


def test_imports_promptbench_lite_v1_cases_and_legacy_payload():
    v1_payload = {
        "format": "promptbench-lite/v1",
        "version": 1,
        "cases": [
            {
                "id": "variant-a",
                "prompt": "Explain Aether OS",
                "checks": {"must_contain": ["Aether"], "min_chars": 15},
            },
            {
                "id": "variant-b",
                "prompt": "Summarize Aether OS",
                "required": ["Summarize"],
                "forbidden": ["secret"],
                "minChars": 10,
            },
        ],
    }
    rows = parse_case_upload(json.dumps(v1_payload).encode(), "promptbench-lite.json")
    assert rows == [
        {
            "id": "variant-a",
            "prompt": "Explain Aether OS",
            "required phrases": "Aether",
            "forbidden phrases": "",
            "minimum characters": 15,
        },
        {
            "id": "variant-b",
            "prompt": "Summarize Aether OS",
            "required phrases": "Summarize",
            "forbidden phrases": "secret",
            "minimum characters": 10,
        },
    ]

    legacy_payload = {
        "format": "promptbench-lite/v1",
        "promptA": "Pitch {{product}}",
        "promptB": "Explain {{product}}",
        "variables": '{"product":"Aether"}',
    }
    legacy_rows = parse_case_upload(json.dumps(legacy_payload).encode(), "legacy.json")
    assert [r["id"] for r in legacy_rows] == ["variant-a", "variant-b"]
    assert legacy_rows[0]["prompt"] == "Pitch Aether"
    assert legacy_rows[1]["prompt"] == "Explain Aether"
