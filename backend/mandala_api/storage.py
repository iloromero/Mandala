"""Local SQLite persistence for Mandala Studio projects, history revisions, favorites, and calibration profiles."""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ProjectStore:
    """SQLite-backed local-first store for projects, design history, and calibration profiles."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")  # deleting a project also deletes its history
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS projects (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    recipe_json TEXT NOT NULL,
                    recipe_hash TEXT NOT NULL,
                    is_favorite INTEGER NOT NULL DEFAULT 0,
                    is_template INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS project_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id TEXT NOT NULL,
                    label TEXT NOT NULL,
                    recipe_json TEXT NOT NULL,
                    recipe_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS material_profiles (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    stock_thickness_mm REAL NOT NULL,
                    kerf_mm REAL NOT NULL,
                    kerf_calibrated INTEGER NOT NULL DEFAULT 0,
                    laser_speed_mm_s REAL,
                    pierce_delay_s REAL,
                    hourly_rate REAL,
                    created_at TEXT NOT NULL
                );
                """
            )

    def list_projects(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, name, recipe_hash, is_favorite, is_template, created_at, updated_at FROM projects ORDER BY updated_at DESC"
            ).fetchall()
        return [
            {
                "id": r["id"],
                "name": r["name"],
                "recipe_hash": r["recipe_hash"],
                "is_favorite": bool(r["is_favorite"]),
                "is_template": bool(r["is_template"]),
                "created_at": r["created_at"],
                "updated_at": r["updated_at"],
            }
            for r in rows
        ]

    def get_project(self, project_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
            if not row:
                return None
            hist = conn.execute(
                "SELECT id, label, recipe_hash, created_at FROM project_history WHERE project_id = ? ORDER BY id DESC LIMIT 40",
                (project_id,),
            ).fetchall()
        return {
            "id": row["id"],
            "name": row["name"],
            "recipe": json.loads(row["recipe_json"]),
            "recipe_hash": row["recipe_hash"],
            "is_favorite": bool(row["is_favorite"]),
            "is_template": bool(row["is_template"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "history": [dict(h) for h in hist],
        }

    def save_project(
        self,
        name: str,
        recipe_dict: dict[str, Any],
        project_id: str | None = None,
        is_favorite: bool = False,
        is_template: bool = False,
        history_label: str = "Saved revision",
    ) -> dict[str, Any]:
        pid = project_id or f"proj_{uuid.uuid4().hex[:12]}"
        now = _utc_now()
        r_json = json.dumps(recipe_dict, sort_keys=True)
        r_hash = str(recipe_dict.get("recipe_hash", ""))

        with self._connect() as conn:
            existing = conn.execute("SELECT created_at FROM projects WHERE id = ?", (pid,)).fetchone()
            created_at = existing["created_at"] if existing else now
            conn.execute(
                """
                INSERT INTO projects (id, name, recipe_json, recipe_hash, is_favorite, is_template, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name = excluded.name,
                    recipe_json = excluded.recipe_json,
                    recipe_hash = excluded.recipe_hash,
                    is_favorite = excluded.is_favorite,
                    is_template = excluded.is_template,
                    updated_at = excluded.updated_at
                """,
                (pid, name, r_json, r_hash, int(is_favorite), int(is_template), created_at, now),
            )
            conn.execute(
                "INSERT INTO project_history (project_id, label, recipe_json, recipe_hash, created_at) VALUES (?, ?, ?, ?, ?)",
                (pid, history_label, r_json, r_hash, now),
            )
        return self.get_project(pid)  # type: ignore[return-value]

    def delete_project(self, project_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
            return cur.rowcount > 0
