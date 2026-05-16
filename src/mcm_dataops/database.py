"""SQLite helpers for MCM-DataOps."""

from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

DEFAULT_DB_FILENAME = "mcm_dataops.db"
DATASET_STATUS_VALUES = ("draft", "locked", "deprecated")
EXPERIMENT_STATUS_VALUES = (
    "candidate",
    "accepted",
    "rejected",
    "failure_case",
    "needs_review",
)

DATASET_COLUMNS = [
    "data_id",
    "file_name",
    "file_path",
    "sha256",
    "rows",
    "columns",
    "column_names",
    "missing_summary",
    "duplicate_rows",
    "target_column",
    "notes",
    "status",
    "status_reason",
    "created_at",
]

EXPERIMENT_COLUMNS = [
    "run_id",
    "data_id",
    "experiment_name",
    "model_name",
    "metrics",
    "config_path",
    "predictions_path",
    "figures_dir",
    "notes_path",
    "status",
    "imported_at",
]

FIGURE_COLUMNS = [
    "figure_id",
    "run_id",
    "data_id",
    "file_path",
    "caption",
    "figure_type",
    "used_in_paper",
    "created_at",
]

COMMENT_COLUMNS = [
    "comment_id",
    "run_id",
    "author",
    "content",
    "created_at",
]

DECISION_LOG_COLUMNS = [
    "decision_id",
    "decision",
    "reason",
    "related_experiment_ids",
    "created_by",
    "created_at",
]

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS datasets (
    data_id TEXT PRIMARY KEY,
    file_name TEXT NOT NULL,
    file_path TEXT NOT NULL,
    sha256 TEXT NOT NULL UNIQUE,
    rows INTEGER NOT NULL,
    columns INTEGER NOT NULL,
    column_names TEXT NOT NULL,
    missing_summary TEXT NOT NULL,
    duplicate_rows INTEGER NOT NULL,
    target_column TEXT,
    notes TEXT,
    status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'locked', 'deprecated')),
    status_reason TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS experiments (
    run_id TEXT PRIMARY KEY,
    data_id TEXT NOT NULL,
    experiment_name TEXT NOT NULL,
    model_name TEXT NOT NULL,
    metrics TEXT NOT NULL,
    config_path TEXT NOT NULL,
    predictions_path TEXT,
    figures_dir TEXT,
    notes_path TEXT,
    status TEXT NOT NULL DEFAULT 'candidate' CHECK (
        status IN ('candidate', 'accepted', 'rejected', 'failure_case', 'needs_review')
    ),
    imported_at TEXT NOT NULL,
    FOREIGN KEY (data_id) REFERENCES datasets (data_id)
);

CREATE TABLE IF NOT EXISTS figures (
    figure_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    data_id TEXT NOT NULL,
    file_path TEXT NOT NULL,
    caption TEXT,
    figure_type TEXT NOT NULL,
    used_in_paper INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    FOREIGN KEY (run_id) REFERENCES experiments (run_id),
    FOREIGN KEY (data_id) REFERENCES datasets (data_id)
);

CREATE TABLE IF NOT EXISTS comments (
    comment_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    author TEXT NOT NULL,
    content TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (run_id) REFERENCES experiments (run_id)
);

CREATE TABLE IF NOT EXISTS decision_logs (
    decision_id TEXT PRIMARY KEY,
    decision TEXT NOT NULL,
    reason TEXT NOT NULL,
    related_experiment_ids TEXT NOT NULL,
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


def get_project_root(project_root: Path | None = None) -> Path:
    """Return the resolved project root."""

    return (project_root or Path.cwd()).resolve()


def default_db_path(project_root: Path | None = None) -> Path:
    """Return the SQLite database path under ``storage/``."""

    root_dir = get_project_root(project_root)
    return root_dir / "storage" / DEFAULT_DB_FILENAME


def initialize_database(project_root: Path | None = None) -> Path:
    """Create the SQLite database and required tables if they do not exist."""

    db_path = default_db_path(project_root)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(db_path) as connection:
        connection.executescript(SCHEMA_SQL)
        _migrate_schema(connection)
        connection.commit()

    return db_path


def get_connection(project_root: Path | None = None) -> sqlite3.Connection:
    """Return a SQLite connection with row access by column name."""

    db_path = initialize_database(project_root)
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    return connection


def row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    """Convert a SQLite row to a plain dictionary."""

    if row is None:
        return None
    return {key: row[key] for key in row.keys()}


def insert_dataset(record: dict[str, Any], project_root: Path | None = None) -> None:
    """Insert one dataset record."""

    placeholders = ", ".join(f":{column}" for column in DATASET_COLUMNS)
    columns_sql = ", ".join(DATASET_COLUMNS)
    query = f"INSERT INTO datasets ({columns_sql}) VALUES ({placeholders})"

    with get_connection(project_root) as connection:
        connection.execute(query, record)
        connection.commit()


def fetch_dataset_by_id(data_id: str, project_root: Path | None = None) -> dict[str, Any] | None:
    """Fetch one dataset by ID."""

    query = "SELECT * FROM datasets WHERE data_id = ?"
    with get_connection(project_root) as connection:
        row = connection.execute(query, (data_id,)).fetchone()
    return row_to_dict(row)


def fetch_dataset_by_sha256(
    sha256: str,
    project_root: Path | None = None,
) -> dict[str, Any] | None:
    """Fetch one dataset by content hash."""

    query = "SELECT * FROM datasets WHERE sha256 = ?"
    with get_connection(project_root) as connection:
        row = connection.execute(query, (sha256,)).fetchone()
    return row_to_dict(row)


def list_datasets(project_root: Path | None = None) -> list[dict[str, Any]]:
    """Return all datasets in reverse creation order."""

    query = "SELECT * FROM datasets ORDER BY created_at DESC, data_id DESC"
    with get_connection(project_root) as connection:
        rows = connection.execute(query).fetchall()
    return [row_to_dict(row) for row in rows]


def update_dataset_status(
    data_id: str,
    status: str,
    *,
    reason: str | None = None,
    project_root: Path | None = None,
) -> dict[str, Any]:
    """Update one dataset status and return the refreshed record."""

    if status not in DATASET_STATUS_VALUES:
        allowed = ", ".join(DATASET_STATUS_VALUES)
        raise ValueError(f"Unsupported dataset status '{status}'. Allowed values: {allowed}")

    record = fetch_dataset_by_id(data_id, project_root)
    if record is None:
        raise ValueError(f"Dataset ID not found: {data_id}")

    normalized_reason = None if status != "deprecated" else (reason or "").strip()
    if status == "deprecated" and not normalized_reason:
        raise ValueError("A deprecation reason is required when marking a dataset as deprecated.")

    query = "UPDATE datasets SET status = ?, status_reason = ? WHERE data_id = ?"
    with get_connection(project_root) as connection:
        connection.execute(query, (status, normalized_reason, data_id))
        connection.commit()

    refreshed = fetch_dataset_by_id(data_id, project_root)
    if refreshed is None:  # pragma: no cover - guarded by the update above
        raise ValueError(f"Dataset ID disappeared after update: {data_id}")
    return refreshed


def fetch_recommended_dataset(project_root: Path | None = None) -> dict[str, Any] | None:
    """Return the latest locked dataset, which acts as the recommended version."""

    query = (
        "SELECT * FROM datasets WHERE status = 'locked' "
        "ORDER BY created_at DESC, data_id DESC LIMIT 1"
    )
    with get_connection(project_root) as connection:
        row = connection.execute(query).fetchone()
    return row_to_dict(row)


def insert_experiment(record: dict[str, Any], project_root: Path | None = None) -> None:
    """Insert one experiment record."""

    placeholders = ", ".join(f":{column}" for column in EXPERIMENT_COLUMNS)
    columns_sql = ", ".join(EXPERIMENT_COLUMNS)
    query = f"INSERT INTO experiments ({columns_sql}) VALUES ({placeholders})"

    with get_connection(project_root) as connection:
        connection.execute(query, record)
        connection.commit()


def fetch_experiment_by_id(
    run_id: str,
    project_root: Path | None = None,
) -> dict[str, Any] | None:
    """Fetch one experiment by run ID."""

    query = "SELECT * FROM experiments WHERE run_id = ?"
    with get_connection(project_root) as connection:
        row = connection.execute(query, (run_id,)).fetchone()
    return row_to_dict(row)


def list_experiments(
    project_root: Path | None = None,
    *,
    statuses: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Return all experiments in reverse import order."""

    if statuses == []:
        return []

    with get_connection(project_root) as connection:
        if statuses:
            placeholders = ", ".join("?" for _ in statuses)
            query = (
                f"SELECT * FROM experiments WHERE status IN ({placeholders}) "
                "ORDER BY imported_at DESC, run_id DESC"
            )
            rows = connection.execute(query, tuple(statuses)).fetchall()
        else:
            query = "SELECT * FROM experiments ORDER BY imported_at DESC, run_id DESC"
            rows = connection.execute(query).fetchall()
    return [row_to_dict(row) for row in rows]


def update_experiment_status(
    run_id: str,
    status: str,
    project_root: Path | None = None,
) -> dict[str, Any]:
    """Update one experiment status and return the refreshed record."""

    if status not in EXPERIMENT_STATUS_VALUES:
        allowed = ", ".join(EXPERIMENT_STATUS_VALUES)
        raise ValueError(f"Unsupported experiment status '{status}'. Allowed values: {allowed}")

    query = "UPDATE experiments SET status = ? WHERE run_id = ?"
    with get_connection(project_root) as connection:
        connection.execute(query, (status, run_id))
        connection.commit()

    refreshed = fetch_experiment_by_id(run_id, project_root)
    if refreshed is None:
        raise ValueError(f"Experiment run ID not found: {run_id}")
    return refreshed


def insert_figure(record: dict[str, Any], project_root: Path | None = None) -> None:
    """Insert one figure record."""

    placeholders = ", ".join(f":{column}" for column in FIGURE_COLUMNS)
    columns_sql = ", ".join(FIGURE_COLUMNS)
    query = f"INSERT INTO figures ({columns_sql}) VALUES ({placeholders})"

    with get_connection(project_root) as connection:
        connection.execute(query, record)
        connection.commit()


def fetch_figure_by_id(
    figure_id: str,
    project_root: Path | None = None,
) -> dict[str, Any] | None:
    """Fetch one figure by ID."""

    query = "SELECT * FROM figures WHERE figure_id = ?"
    with get_connection(project_root) as connection:
        row = connection.execute(query, (figure_id,)).fetchone()
    return row_to_dict(row)


def list_figures_by_run_id(
    run_id: str,
    project_root: Path | None = None,
) -> list[dict[str, Any]]:
    """Return all figures for one experiment run."""

    query = "SELECT * FROM figures WHERE run_id = ? ORDER BY created_at ASC, figure_id ASC"
    with get_connection(project_root) as connection:
        rows = connection.execute(query, (run_id,)).fetchall()
    return [row_to_dict(row) for row in rows]


def list_figures_by_run_ids(
    run_ids: list[str],
    project_root: Path | None = None,
) -> list[dict[str, Any]]:
    """Return figures for the given runs."""

    if not run_ids:
        return []

    placeholders = ", ".join("?" for _ in run_ids)
    query = (
        f"SELECT * FROM figures WHERE run_id IN ({placeholders}) "
        "ORDER BY created_at ASC, figure_id ASC"
    )
    with get_connection(project_root) as connection:
        rows = connection.execute(query, tuple(run_ids)).fetchall()
    return [row_to_dict(row) for row in rows]


def update_figure(
    figure_id: str,
    *,
    caption: str | None,
    used_in_paper: int,
    project_root: Path | None = None,
) -> dict[str, Any]:
    """Update mutable figure metadata and return the refreshed record."""

    query = "UPDATE figures SET caption = ?, used_in_paper = ? WHERE figure_id = ?"
    with get_connection(project_root) as connection:
        connection.execute(query, (caption, used_in_paper, figure_id))
        connection.commit()

    refreshed = fetch_figure_by_id(figure_id, project_root)
    if refreshed is None:
        raise ValueError(f"Figure ID not found: {figure_id}")
    return refreshed


def insert_comment(record: dict[str, Any], project_root: Path | None = None) -> None:
    """Insert one teammate comment."""

    placeholders = ", ".join(f":{column}" for column in COMMENT_COLUMNS)
    columns_sql = ", ".join(COMMENT_COLUMNS)
    query = f"INSERT INTO comments ({columns_sql}) VALUES ({placeholders})"

    with get_connection(project_root) as connection:
        connection.execute(query, record)
        connection.commit()


def list_comments_by_run_id(
    run_id: str,
    project_root: Path | None = None,
) -> list[dict[str, Any]]:
    """Return teammate comments for one experiment run."""

    query = "SELECT * FROM comments WHERE run_id = ? ORDER BY created_at ASC, comment_id ASC"
    with get_connection(project_root) as connection:
        rows = connection.execute(query, (run_id,)).fetchall()
    return [row_to_dict(row) for row in rows]


def insert_decision_log(record: dict[str, Any], project_root: Path | None = None) -> None:
    """Insert one team decision-log record."""

    placeholders = ", ".join(f":{column}" for column in DECISION_LOG_COLUMNS)
    columns_sql = ", ".join(DECISION_LOG_COLUMNS)
    query = f"INSERT INTO decision_logs ({columns_sql}) VALUES ({placeholders})"

    with get_connection(project_root) as connection:
        connection.execute(query, record)
        connection.commit()


def list_decision_logs(project_root: Path | None = None) -> list[dict[str, Any]]:
    """Return team decision logs in reverse creation order."""

    query = "SELECT * FROM decision_logs ORDER BY created_at DESC, decision_id DESC"
    with get_connection(project_root) as connection:
        rows = connection.execute(query).fetchall()
    return [row_to_dict(row) for row in rows]


def dataset_exists(data_id: str, project_root: Path | None = None) -> bool:
    """Return whether the dataset ID exists."""

    return fetch_dataset_by_id(data_id, project_root) is not None


def generate_sequential_id(
    prefix: str,
    table_name: str,
    id_column: str,
    project_root: Path | None = None,
    now: datetime | None = None,
) -> str:
    """Generate IDs such as ``DATA_20260514_001``."""

    timestamp = now or datetime.now()
    date_code = timestamp.strftime("%Y%m%d")
    like_pattern = f"{prefix}_{date_code}_%"
    query = (
        f"SELECT {id_column} FROM {table_name} "
        f"WHERE {id_column} LIKE ? ORDER BY {id_column} DESC LIMIT 1"
    )

    with get_connection(project_root) as connection:
        row = connection.execute(query, (like_pattern,)).fetchone()

    if row is None:
        sequence = 1
    else:
        last_identifier = row[id_column]
        sequence = int(last_identifier.rsplit("_", maxsplit=1)[-1]) + 1

    return f"{prefix}_{date_code}_{sequence:03d}"


def _migrate_schema(connection: sqlite3.Connection) -> None:
    """Apply lightweight forward-only schema migrations for the current app version."""

    dataset_columns = _table_columns(connection, "datasets")
    if "status" not in dataset_columns:
        connection.execute(
            "ALTER TABLE datasets ADD COLUMN status TEXT NOT NULL DEFAULT 'draft'"
        )
    if "status_reason" not in dataset_columns:
        connection.execute("ALTER TABLE datasets ADD COLUMN status_reason TEXT")

    experiment_columns = _table_columns(connection, "experiments")
    if "status" not in experiment_columns:
        connection.execute(
            "ALTER TABLE experiments ADD COLUMN status TEXT NOT NULL DEFAULT 'candidate'"
        )


def _table_columns(connection: sqlite3.Connection, table_name: str) -> set[str]:
    """Return the existing column names for one SQLite table."""

    rows = connection.execute(f"PRAGMA table_info({table_name})").fetchall()
    return {str(row[1]) for row in rows}
