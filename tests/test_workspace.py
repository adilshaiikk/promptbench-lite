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
