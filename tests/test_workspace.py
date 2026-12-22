import pytest

from promptbench.core import EvaluationResult, TestCase
from promptbench.workspace import WorkspaceStore


def test_workspace_persists_cases_and_runs(tmp_path):
    db_path = tmp_path / "workspace.sqlite3"
    store = WorkspaceStore(db_path)
    project = store.create_workspace("Customer support")
    assert store.list_workspaces()[0]["name"] == "Customer support"

    cases = [TestCase("case-1", "Reset a password", {"must_contain": ["reset"]}, ("support",))]
    assert store.save_cases(project["id"], cases) == 1

    results = [EvaluationResult("case-1", True, (), "Use the reset link.")]
    saved = store.save_run(project["id"], "Baseline", results, {"total": 1, "passed": 1, "failed": 0, "pass_rate": 1.0})
    assert saved["run_name"] == "Baseline"

    reopened = WorkspaceStore(db_path)
    assert reopened.load_cases(project["id"]) == cases
    history = reopened.list_runs(project["id"])
    assert len(history) == 1
    assert history[0]["summary"]["pass_rate"] == 1.0
    assert reopened.get_run(saved["id"])["results"][0]["output"] == "Use the reset link."


def test_workspace_backup_restores_cases_and_full_run_history(tmp_path):
    store = WorkspaceStore(tmp_path / "workspace.sqlite3")
    source = store.create_workspace("Customer support")
    cases = [TestCase("case-1", "Reset a password", {"must_contain": ["reset"]}, ("support",))]
    store.save_cases(source["id"], cases)
    result = EvaluationResult("case-1", True, (), "Use the reset link.")
    store.save_run(source["id"], "Baseline", [result], {"total": 1, "passed": 1, "failed": 0, "pass_rate": 1.0}, "openai", "model-x")

    backup = store.export_workspace(source["id"])
    restored = store.import_workspace(backup, "Restored support")

    assert restored["name"] == "Restored support"
    assert store.load_cases(restored["id"]) == cases
    history = store.list_runs(restored["id"])
    assert len(history) == 1
    run = store.get_run(history[0]["id"])
    assert run["provider"] == "openai"
    assert run["model"] == "model-x"
    assert run["results"][0]["output"] == "Use the reset link."
    assert run["summary"]["pass_rate"] == 1.0
    assert store.get_workspace(source["id"])["name"] == "Customer support"


@pytest.mark.parametrize("backup", [
    {},
    {"format": "wrong", "version": 1},
    {"format": "promptbench-project", "version": 99},
    {"format": "promptbench-project", "version": 1, "project": {"name": "Broken"}, "test_cases": [], "runs": []},
    {"format": "promptbench-project", "version": 1, "project": {"name": "Broken"}, "test_cases": [
        {"id": "duplicate", "prompt": "One", "checks": {}, "tags": []},
        {"id": "duplicate", "prompt": "Two", "checks": {}, "tags": []},
    ], "runs": []},
])
def test_workspace_rejects_invalid_backup_without_creating_project(tmp_path, backup):
    store = WorkspaceStore(tmp_path / "workspace.sqlite3")
    store.create_workspace("Existing")
    with pytest.raises(ValueError):
        store.import_workspace(backup)
    assert [item["name"] for item in store.list_workspaces()] == ["Existing"]


def test_workspace_rejects_duplicate_names_and_invalid_run_limit(tmp_path):
    store = WorkspaceStore(tmp_path / "workspace.sqlite3")
    store.create_workspace("Project A")
    with pytest.raises(ValueError, match="already exists"):
        store.create_workspace("project a")
    with pytest.raises(ValueError, match="between 1 and 200"):
        store.list_runs("missing", 0)


def test_workspace_rejects_missing_project(tmp_path):
    store = WorkspaceStore(tmp_path / "workspace.sqlite3")
    with pytest.raises(ValueError, match="not found"):
        store.save_cases("missing", [])
