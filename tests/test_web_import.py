import json

import pytest

from promptbench.web_import import parse_case_upload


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
