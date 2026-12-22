"""SQLite-backed project and evaluation history for PromptBench Lite.

The database is local to the process host. On ephemeral hosts, configure a durable
mounted volume or external database before relying on long-term retention.
"""
from __future__ import annotations

import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from .core import TestCase, EvaluationResult


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def database_path() -> Path:
    configured = os.environ.get("PROMPTBENCH_DB_PATH")
    return Path(configured).expanduser() if configured else Path(".promptbench/workspace.sqlite3")


class WorkspaceStore:
    """Small SQLite store for named projects, test cases, and evaluation runs."""

    def __init__(self, path: str | Path | None = None):
        self.path = Path(path) if path is not None else database_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def _initialize(self) -> None:
        with self._connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS workspaces (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL COLLATE NOCASE UNIQUE,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS test_cases (
                    workspace_id TEXT NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
                    case_id TEXT NOT NULL,
                    prompt TEXT NOT NULL,
                    checks_json TEXT NOT NULL,
                    tags_json TEXT NOT NULL,
                    PRIMARY KEY (workspace_id, case_id)
                );
                CREATE TABLE IF NOT EXISTS evaluation_runs (
                    id TEXT PRIMARY KEY,
                    workspace_id TEXT NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
                    run_name TEXT NOT NULL,
                    provider TEXT,
                    model TEXT,
                    created_at TEXT NOT NULL,
                    summary_json TEXT NOT NULL,
                    results_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_runs_workspace_created
                    ON evaluation_runs(workspace_id, created_at DESC);
            """)

    def list_workspaces(self) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT id, name, created_at, updated_at FROM workspaces ORDER BY name COLLATE NOCASE"
            ).fetchall()
        return [dict(row) for row in rows]

    def create_workspace(self, name: str) -> dict[str, Any]:
        clean = name.strip()
        if not clean:
            raise ValueError("Project name cannot be empty.")
        if len(clean) > 80:
            raise ValueError("Project name must be 80 characters or fewer.")
        now, workspace_id = _now(), uuid.uuid4().hex
        try:
            with self._connect() as db:
                db.execute(
                    "INSERT INTO workspaces(id, name, created_at, updated_at) VALUES (?, ?, ?, ?)",
                    (workspace_id, clean, now, now),
                )
        except sqlite3.IntegrityError as exc:
            raise ValueError("A project with that name already exists.") from exc
        return {"id": workspace_id, "name": clean, "created_at": now, "updated_at": now}

    def get_workspace(self, workspace_id: str) -> dict[str, Any] | None:
        with self._connect() as db:
            row = db.execute(
                "SELECT id, name, created_at, updated_at FROM workspaces WHERE id = ?",
                (workspace_id,),
            ).fetchone()
        return dict(row) if row else None

    def save_cases(self, workspace_id: str, cases: Iterable[TestCase]) -> int:
        items = list(cases)
        with self._connect() as db:
            if not db.execute("SELECT 1 FROM workspaces WHERE id = ?", (workspace_id,)).fetchone():
                raise ValueError("Project not found.")
            db.execute("DELETE FROM test_cases WHERE workspace_id = ?", (workspace_id,))
            db.executemany(
                """INSERT INTO test_cases(workspace_id, case_id, prompt, checks_json, tags_json)
                   VALUES (?, ?, ?, ?, ?)""",
                [
                    (workspace_id, c.id, c.prompt,
                     json.dumps(c.checks, ensure_ascii=False, sort_keys=True),
                     json.dumps(list(c.tags), ensure_ascii=False))
                    for c in items
                ],
            )
            db.execute("UPDATE workspaces SET updated_at = ? WHERE id = ?", (_now(), workspace_id))
        return len(items)

    def load_cases(self, workspace_id: str) -> list[TestCase]:
        with self._connect() as db:
            rows = db.execute(
                """SELECT case_id, prompt, checks_json, tags_json FROM test_cases
                   WHERE workspace_id = ? ORDER BY rowid""",
                (workspace_id,),
            ).fetchall()
        return [
            TestCase(row["case_id"], row["prompt"], json.loads(row["checks_json"]),
                     tuple(json.loads(row["tags_json"])))
            for row in rows
        ]

    def save_run(
        self,
        workspace_id: str,
        run_name: str,
        results: Iterable[EvaluationResult],
        summary: dict[str, Any],
        provider: str | None = None,
        model: str | None = None,
    ) -> dict[str, Any]:
        clean_name = run_name.strip() or "Evaluation"
        run_id, created_at = uuid.uuid4().hex, _now()
        result_data = [item.to_dict() for item in results]
        with self._connect() as db:
            if not db.execute("SELECT 1 FROM workspaces WHERE id = ?", (workspace_id,)).fetchone():
                raise ValueError("Project not found.")
            db.execute(
                """INSERT INTO evaluation_runs
                   (id, workspace_id, run_name, provider, model, created_at, summary_json, results_json)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (run_id, workspace_id, clean_name, provider, model, created_at,
                 json.dumps(summary, ensure_ascii=False),
                 json.dumps(result_data, ensure_ascii=False)),
            )
            db.execute("UPDATE workspaces SET updated_at = ? WHERE id = ?", (created_at, workspace_id))
        return {"id": run_id, "workspace_id": workspace_id, "run_name": clean_name,
                "provider": provider, "model": model, "created_at": created_at,
                "summary": summary, "results": result_data}

    def list_runs(self, workspace_id: str, limit: int = 50) -> list[dict[str, Any]]:
        if not 1 <= limit <= 200:
            raise ValueError("Run limit must be between 1 and 200.")
        with self._connect() as db:
            rows = db.execute(
                """SELECT id, run_name, provider, model, created_at, summary_json
                   FROM evaluation_runs WHERE workspace_id = ?
                   ORDER BY created_at DESC LIMIT ?""",
                (workspace_id, limit),
            ).fetchall()
        return [
            {**dict(row), "summary": json.loads(row["summary_json"])}
            for row in rows
        ]

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM evaluation_runs WHERE id = ?", (run_id,)).fetchone()
        if not row:
            return None
        data = dict(row)
        data["summary"] = json.loads(data.pop("summary_json"))
        data["results"] = json.loads(data.pop("results_json"))
        return data

    def export_workspace(self, workspace_id: str) -> dict[str, Any]:
        """Return a portable versioned project backup, including saved run details."""
        project = self.get_workspace(workspace_id)
        if project is None:
            raise ValueError("Project not found.")
        with self._connect() as db:
            rows = db.execute(
                """SELECT id, run_name, provider, model, created_at, summary_json, results_json
                   FROM evaluation_runs WHERE workspace_id = ? ORDER BY created_at, id""",
                (workspace_id,),
            ).fetchall()
        return {
            "format": "promptbench-project",
            "version": 1,
            "project": {"name": project["name"]},
            "test_cases": [
                {"id": case.id, "prompt": case.prompt, "checks": case.checks, "tags": list(case.tags)}
                for case in self.load_cases(workspace_id)
            ],
            "runs": [
                {"run_name": row["run_name"], "provider": row["provider"], "model": row["model"],
                 "created_at": row["created_at"], "summary": json.loads(row["summary_json"]),
                 "results": json.loads(row["results_json"])}
                for row in rows
            ],
        }

    def import_workspace(self, payload: dict[str, Any], name: str | None = None) -> dict[str, Any]:
        """Restore a backup as a new project, leaving all existing projects untouched."""
        try:
            if not isinstance(payload, dict) or payload.get("format") != "promptbench-project":
                raise ValueError("This file is not a PromptBench project backup.")
            if payload.get("version") != 1:
                raise ValueError("This project backup version is not supported.")
            project_data = payload.get("project")
            cases_data, runs_data = payload.get("test_cases"), payload.get("runs")
            if not isinstance(project_data, dict) or not isinstance(cases_data, list) or not isinstance(runs_data, list):
                raise ValueError("The project backup has an invalid structure.")
            project_name = name or project_data.get("name")
            if not isinstance(project_name, str):
                raise ValueError("The project backup is missing its name.")
            cases = []
            seen_ids = set()
            for item in cases_data:
                if not isinstance(item, dict):
                    raise ValueError("A test case in the backup is invalid.")
                case_id, prompt = item.get("id"), item.get("prompt")
                checks, tags = item.get("checks", {}), item.get("tags", [])
                if not isinstance(case_id, str) or not case_id.strip() or not isinstance(prompt, str) or not prompt.strip():
                    raise ValueError("Each backed up test case needs an ID and prompt.")
                if case_id in seen_ids or not isinstance(checks, dict) or not isinstance(tags, list) or not all(isinstance(tag, str) for tag in tags):
                    raise ValueError("The project backup contains invalid or duplicate test cases.")
                seen_ids.add(case_id)
                cases.append(TestCase(case_id, prompt, checks, tuple(tags)))
            if not cases:
                raise ValueError("The project backup must include at least one test case.")
            for run in runs_data:
                if (not isinstance(run, dict) or not isinstance(run.get("summary"), dict)
                    or not isinstance(run.get("results"), list)
                    or not isinstance(run.get("run_name"), str)):
                    raise ValueError("The project backup contains an invalid evaluation run.")
        except (AttributeError, TypeError) as exc:
            raise ValueError("The project backup has an invalid structure.") from exc

        project = self.create_workspace(project_name)
        try:
            self.save_cases(project["id"], cases)
            for run in runs_data:
                with self._connect() as db:
                    db.execute(
                        """INSERT INTO evaluation_runs
                           (id, workspace_id, run_name, provider, model, created_at, summary_json, results_json)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                        (uuid.uuid4().hex, project["id"], run["run_name"],
                         run.get("provider") if isinstance(run.get("provider"), str) else None,
                         run.get("model") if isinstance(run.get("model"), str) else None,
                         run.get("created_at") if isinstance(run.get("created_at"), str) else _now(),
                         json.dumps(run["summary"], ensure_ascii=False),
                         json.dumps(run["results"], ensure_ascii=False)),
                    )
            return project
        except Exception:
            with self._connect() as db:
                db.execute("DELETE FROM workspaces WHERE id = ?", (project["id"],))
            raise
