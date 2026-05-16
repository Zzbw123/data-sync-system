"""SQLite initialization and small query helpers."""

from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

from app.core.config import DATABASE_PATH


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS datasets (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    file_path TEXT NOT NULL,
    file_type TEXT NOT NULL,
    file_hash TEXT NOT NULL,
    rows_count INTEGER NOT NULL,
    columns_count INTEGER NOT NULL,
    columns_json TEXT NOT NULL,
    registered_at TEXT NOT NULL,
    note TEXT
);

CREATE TABLE IF NOT EXISTS experiments (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    experiment_path TEXT NOT NULL,
    dataset_id TEXT NOT NULL,
    config_path TEXT NOT NULL,
    result_table_path TEXT,
    figures_dir TEXT,
    summary_path TEXT,
    imported_at TEXT NOT NULL,
    note TEXT,
    FOREIGN KEY (dataset_id) REFERENCES datasets (id)
);

CREATE TABLE IF NOT EXISTS experiment_metrics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    experiment_id TEXT NOT NULL,
    metric_name TEXT NOT NULL,
    metric_value TEXT NOT NULL,
    metric_type TEXT NOT NULL,
    FOREIGN KEY (experiment_id) REFERENCES experiments (id)
);

CREATE TABLE IF NOT EXISTS evidence_exports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    export_path TEXT NOT NULL,
    created_at TEXT NOT NULL,
    content_summary TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    is_admin INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS project_members (
    project_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('owner', 'editor', 'viewer')),
    PRIMARY KEY (project_id, user_id),
    FOREIGN KEY (project_id) REFERENCES projects (id),
    FOREIGN KEY (user_id) REFERENCES users (id)
);

CREATE TABLE IF NOT EXISTS charts (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    experiment_id TEXT,
    source_type TEXT NOT NULL CHECK (source_type IN ('dataset', 'experiment_result')),
    source_id TEXT NOT NULL,
    creator_id TEXT,
    chart_type TEXT NOT NULL CHECK (chart_type IN ('line', 'bar', 'scatter', 'heatmap')),
    title TEXT NOT NULL,
    config_json TEXT NOT NULL,
    image_path TEXT NOT NULL,
    file_format TEXT NOT NULL,
    width INTEGER NOT NULL,
    height INTEGER NOT NULL,
    dpi INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (project_id) REFERENCES projects (id)
);
"""


def initialize_database(db_path: Path | None = None) -> Path:
    """Create the SQLite file and first-version tables."""

    resolved_path = (db_path or DATABASE_PATH).resolve()
    resolved_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(resolved_path) as connection:
        connection.executescript(SCHEMA_SQL)
        _migrate_charts_heatmap_constraint(connection)
        connection.commit()
    return resolved_path


def _migrate_charts_heatmap_constraint(connection: sqlite3.Connection) -> None:
    """Rebuild old charts table when its CHECK constraint lacks heatmap."""

    row = connection.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'charts'"
    ).fetchone()
    if row is None:
        return
    create_sql = str(row[0] or "")
    if "'heatmap'" in create_sql:
        return

    connection.execute("PRAGMA foreign_keys = OFF")
    connection.execute("ALTER TABLE charts RENAME TO charts_old")
    connection.execute(
        """
        CREATE TABLE charts (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL,
            experiment_id TEXT,
            source_type TEXT NOT NULL CHECK (source_type IN ('dataset', 'experiment_result')),
            source_id TEXT NOT NULL,
            creator_id TEXT,
            chart_type TEXT NOT NULL CHECK (chart_type IN ('line', 'bar', 'scatter', 'heatmap')),
            title TEXT NOT NULL,
            config_json TEXT NOT NULL,
            image_path TEXT NOT NULL,
            file_format TEXT NOT NULL,
            width INTEGER NOT NULL,
            height INTEGER NOT NULL,
            dpi INTEGER NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (project_id) REFERENCES projects (id)
        )
        """
    )
    connection.execute(
        """
        INSERT INTO charts (
            id, project_id, experiment_id, source_type, source_id, creator_id,
            chart_type, title, config_json, image_path, file_format,
            width, height, dpi, created_at
        )
        SELECT
            id, project_id, experiment_id, source_type, source_id, creator_id,
            chart_type, title, config_json, image_path, file_format,
            width, height, dpi, created_at
        FROM charts_old
        """
    )
    connection.execute("DROP TABLE charts_old")
    connection.execute("PRAGMA foreign_keys = ON")


def get_connection(db_path: Path | None = None) -> sqlite3.Connection:
    """Return a SQLite connection with dict-like rows."""

    resolved_path = initialize_database(db_path)
    connection = sqlite3.connect(resolved_path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    """Convert one SQLite row to a plain dictionary."""

    if row is None:
        return None
    return {key: row[key] for key in row.keys()}


def rows_to_dicts(rows: Iterable[sqlite3.Row]) -> list[dict[str, Any]]:
    """Convert SQLite rows to dictionaries."""

    return [row_to_dict(row) for row in rows if row is not None]


def current_timestamp() -> str:
    """Return a local ISO timestamp with second precision."""

    return datetime.now().isoformat(timespec="seconds")


def generate_text_id(prefix: str, table_name: str, id_column: str = "id") -> str:
    """Generate IDs such as DATA_20260514_001."""

    date_code = datetime.now().strftime("%Y%m%d")
    like_pattern = f"{prefix}_{date_code}_%"
    query = (
        f"SELECT {id_column} FROM {table_name} "
        f"WHERE {id_column} LIKE ? ORDER BY {id_column} DESC LIMIT 1"
    )
    with get_connection() as connection:
        row = connection.execute(query, (like_pattern,)).fetchone()
    sequence = 1 if row is None else int(str(row[id_column]).rsplit("_", 1)[-1]) + 1
    return f"{prefix}_{date_code}_{sequence:03d}"
