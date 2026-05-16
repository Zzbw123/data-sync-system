"""Managed workspace cleanup helpers."""

from __future__ import annotations

import json
import re
import shutil
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from mcm_dataops.database import DEFAULT_DB_FILENAME, get_project_root

BACKEND_DB_FILENAME = "mcm_evidence_chain.db"
MANAGED_RESET_SCOPES = ("databases", "uploads", "runs")
RUN_SOURCE_LABELS = {
    "cli_db": "CLI_DB",
    "backend_db": "BACKEND_DB",
    "filesystem": "FILESYSTEM",
}
DATASET_SOURCE_LABELS = {
    "cli_db": "CLI_DB",
    "backend_db": "BACKEND_DB",
}


@dataclass
class WorkspaceResetSummary:
    """Summary of one managed workspace reset."""

    project_root: Path
    selected_scopes: tuple[str, ...]
    removed_databases: list[Path]
    removed_directories: list[Path]
    removed_run_directories: list[Path]
    recreated_directories: list[Path]


@dataclass
class ManagedRunCandidate:
    """One imported run that can be cleaned up."""

    run_id: str
    experiment_name: str
    dataset_id: str
    run_dir: Path | None
    sources: tuple[str, ...]
    imported_at: str | None

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-friendly representation."""

        return {
            "run_id": self.run_id,
            "experiment_name": self.experiment_name,
            "dataset_id": self.dataset_id,
            "run_dir": str(self.run_dir) if self.run_dir is not None else None,
            "sources": list(self.sources),
            "sources_text": " + ".join(RUN_SOURCE_LABELS[source] for source in self.sources),
            "imported_at": self.imported_at,
        }


@dataclass
class ManagedRunCleanupSummary:
    """Summary of one targeted imported-run cleanup."""

    project_root: Path
    run_ids: tuple[str, ...]
    removed_run_directories: list[Path]
    removed_cli_experiments: int
    removed_cli_figures: int
    removed_cli_comments: int
    removed_cli_decision_logs: int
    removed_backend_experiments: int
    removed_backend_metrics: int


@dataclass
class ManagedDatasetCandidate:
    """One dataset that can be cleaned up."""

    data_id: str
    dataset_name: str
    file_path: Path | None
    sources: tuple[str, ...]
    created_at: str | None
    managed_file: bool

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-friendly representation."""

        return {
            "data_id": self.data_id,
            "dataset_name": self.dataset_name,
            "file_path": str(self.file_path) if self.file_path is not None else None,
            "sources": list(self.sources),
            "sources_text": " + ".join(DATASET_SOURCE_LABELS[source] for source in self.sources),
            "created_at": self.created_at,
            "managed_file": self.managed_file,
        }


@dataclass
class ManagedDatasetCleanupSummary:
    """Summary of one targeted dataset cleanup."""

    project_root: Path
    data_ids: tuple[str, ...]
    removed_cli_datasets: int
    removed_backend_datasets: int
    removed_managed_files: list[Path]
    retained_external_files: list[Path]


def preview_workspace_cleanup(
    project_root: Path | None = None,
    *,
    scopes: list[str] | tuple[str, ...] | None = None,
    run_ids: list[str] | tuple[str, ...] | None = None,
    data_ids: list[str] | tuple[str, ...] | None = None,
) -> dict[str, Any]:
    """Return a structured preview of one cleanup request."""

    selection_modes = sum(bool(option) for option in (scopes, run_ids, data_ids))
    if selection_modes > 1:
        raise ValueError("`scopes`, `run_ids`, and `data_ids` cannot be combined.")

    root_dir = get_project_root(project_root)
    storage_dir = root_dir / "storage"
    uploads_dir = storage_dir / "uploads"
    experiments_dir = root_dir / "experiments"

    if run_ids:
        normalized_run_ids = _normalize_run_ids(run_ids)
        candidates_by_id = {record["run_id"]: record for record in list_managed_runs(root_dir)}
        missing_run_ids = [run_id for run_id in normalized_run_ids if run_id not in candidates_by_id]
        if missing_run_ids:
            raise ValueError(f"Managed imported run ID not found: {', '.join(missing_run_ids)}")

        items: list[dict[str, Any]] = []
        for run_id in normalized_run_ids:
            candidate = candidates_by_id[run_id]
            items.append(
                {
                    "kind": "run",
                    "title": f"{run_id} / {candidate['experiment_name']}",
                    "path": candidate.get("run_dir"),
                    "note": (
                        f"dataset: {candidate['dataset_id']} | sources: {candidate['sources_text']} | "
                        "Will remove the imported directory plus CLI/backend experiment records."
                    ),
                }
            )
        return {
            "mode": "runs",
            "message": "Preview ready. Review the selected imported runs before cleanup.",
            "items": items,
            "blocking_messages": [],
        }

    if data_ids:
        normalized_data_ids = _normalize_data_ids(data_ids)
        candidates_by_id = {record["data_id"]: record for record in list_managed_datasets(root_dir)}
        missing_data_ids = [data_id for data_id in normalized_data_ids if data_id not in candidates_by_id]
        if missing_data_ids:
            raise ValueError(f"Managed dataset ID not found: {', '.join(missing_data_ids)}")

        references = _collect_dataset_references(root_dir, normalized_data_ids)
        blocking_messages = [
            f"{data_id} is still referenced by experiments: {', '.join(run_ids)}"
            for data_id, run_ids in sorted(references.items())
        ]

        items = []
        for data_id in normalized_data_ids:
            candidate = candidates_by_id[data_id]
            file_path = candidate.get("file_path")
            managed_file = bool(candidate.get("managed_file"))
            items.append(
                {
                    "kind": "dataset",
                    "title": f"{data_id} / {candidate['dataset_name']}",
                    "path": file_path,
                    "note": (
                        f"sources: {candidate['sources_text']} | "
                        + (
                            "Managed upload file will be deleted together with DB records."
                            if managed_file
                            else "External file will be kept. Only DB records will be removed."
                        )
                    ),
                }
            )
        return {
            "mode": "datasets",
            "message": "Preview ready. Review the selected datasets before cleanup.",
            "items": items,
            "blocking_messages": blocking_messages,
        }

    selected_scopes = _normalize_scopes(scopes)
    items = []

    if "databases" in selected_scopes:
        for database_path in (
            storage_dir / DEFAULT_DB_FILENAME,
            storage_dir / BACKEND_DB_FILENAME,
        ):
            if database_path.exists():
                items.append(
                    {
                        "kind": "database",
                        "title": database_path.name,
                        "path": str(database_path.resolve()),
                        "note": "SQLite database file that will be deleted and recreated empty on demand.",
                    }
                )

    if "uploads" in selected_scopes and uploads_dir.exists():
        items.append(
            {
                "kind": "uploads",
                "title": "Managed uploads directory",
                "path": str(uploads_dir.resolve()),
                "note": "All uploaded dataset and experiment files under storage/uploads will be removed.",
            }
        )

    if "runs" in selected_scopes and experiments_dir.exists():
        for run_dir in sorted(path for path in experiments_dir.iterdir() if _is_managed_run_directory(path)):
            items.append(
                {
                    "kind": "run_directory",
                    "title": run_dir.name,
                    "path": str(run_dir.resolve()),
                    "note": "Imported RUN_* experiment directory that will be removed.",
                }
            )

    return {
        "mode": "scopes",
        "message": "Preview ready. Review the managed files and directories before cleanup.",
        "items": items,
        "blocking_messages": [],
    }


def reset_workspace(
    project_root: Path | None = None,
    *,
    scopes: list[str] | tuple[str, ...] | None = None,
) -> str:
    """Delete managed workspace content for the selected scopes."""

    root_dir = get_project_root(project_root)
    storage_dir = root_dir / "storage"
    uploads_dir = storage_dir / "uploads"
    experiments_dir = root_dir / "experiments"
    selected_scopes = _normalize_scopes(scopes)

    removed_databases: list[Path] = []
    removed_directories: list[Path] = []
    removed_run_directories: list[Path] = []

    if "databases" in selected_scopes:
        for database_path in (
            storage_dir / DEFAULT_DB_FILENAME,
            storage_dir / BACKEND_DB_FILENAME,
        ):
            if database_path.exists():
                _remove_file(database_path, root_dir)
                removed_databases.append(database_path.resolve())

    if "uploads" in selected_scopes and uploads_dir.exists():
        _remove_directory_tree(uploads_dir, root_dir)
        removed_directories.append(uploads_dir.resolve())

    if "runs" in selected_scopes and experiments_dir.exists():
        for run_dir in sorted(path for path in experiments_dir.iterdir() if _is_managed_run_directory(path)):
            _remove_directory_tree(run_dir, root_dir)
            removed_run_directories.append(run_dir.resolve())

    recreated_directories: list[Path] = []
    if "databases" in selected_scopes or "uploads" in selected_scopes:
        recreated_directories.append(storage_dir)
    if "uploads" in selected_scopes:
        recreated_directories.extend([uploads_dir / "datasets", uploads_dir / "experiments"])
    if "runs" in selected_scopes:
        recreated_directories.append(experiments_dir)

    for directory in recreated_directories:
        directory.mkdir(parents=True, exist_ok=True)

    summary = WorkspaceResetSummary(
        project_root=root_dir,
        selected_scopes=selected_scopes,
        removed_databases=removed_databases,
        removed_directories=removed_directories,
        removed_run_directories=removed_run_directories,
        recreated_directories=[directory.resolve() for directory in recreated_directories],
    )
    return _format_reset_summary(summary)


def list_managed_runs(project_root: Path | None = None) -> list[dict[str, Any]]:
    """Return imported runs collected from managed databases and directories."""

    root_dir = get_project_root(project_root)
    experiments_dir = root_dir / "experiments"
    cli_db_path = root_dir / "storage" / DEFAULT_DB_FILENAME
    backend_db_path = root_dir / "storage" / BACKEND_DB_FILENAME
    merged: dict[str, dict[str, Any]] = {}

    for record in _read_cli_runs(cli_db_path):
        _merge_managed_run(
            merged,
            record["run_id"],
            experiment_name=record["experiment_name"],
            dataset_id=record["dataset_id"],
            run_dir=_safe_optional_directory(record["run_dir"]),
            source="cli_db",
            imported_at=record["imported_at"],
        )

    for record in _read_backend_runs(backend_db_path):
        _merge_managed_run(
            merged,
            record["run_id"],
            experiment_name=record["experiment_name"],
            dataset_id=record["dataset_id"],
            run_dir=_safe_optional_directory(record["run_dir"]),
            source="backend_db",
            imported_at=record["imported_at"],
        )

    if experiments_dir.exists():
        for run_dir in sorted(
            (path for path in experiments_dir.iterdir() if _is_managed_run_directory(path)),
            key=lambda item: item.name,
            reverse=True,
        ):
            _merge_managed_run(
                merged,
                run_dir.name,
                experiment_name=run_dir.name,
                dataset_id="-",
                run_dir=run_dir.resolve(),
                source="filesystem",
                imported_at=None,
            )

    candidates = sorted(
        (
            ManagedRunCandidate(
                run_id=run_id,
                experiment_name=str(payload["experiment_name"]),
                dataset_id=str(payload["dataset_id"]),
                run_dir=payload["run_dir"],
                sources=tuple(payload["sources"]),
                imported_at=payload["imported_at"],
            )
            for run_id, payload in merged.items()
        ),
        key=lambda candidate: (
            candidate.imported_at is None,
            candidate.imported_at or "",
            candidate.run_id,
        ),
        reverse=True,
    )
    return [candidate.to_dict() for candidate in candidates]


def render_managed_runs(project_root: Path | None = None, *, json_output: bool = False) -> str:
    """Render managed imported runs for CLI or script consumption."""

    records = list_managed_runs(project_root)
    if json_output:
        return json.dumps(records, ensure_ascii=False, indent=2)
    if not records:
        return "No managed imported experiments found."

    lines = ["Managed imported experiments:"]
    for index, record in enumerate(records, start=1):
        lines.append(
            f"{index}. {record['run_id']} | {record['experiment_name']} | "
            f"dataset: {record['dataset_id']} | sources: {record['sources_text']}"
        )
    return "\n".join(lines)


def cleanup_managed_runs(
    run_ids: list[str] | tuple[str, ...],
    project_root: Path | None = None,
) -> str:
    """Delete selected imported runs from managed databases and run directories."""

    root_dir = get_project_root(project_root)
    cli_db_path = root_dir / "storage" / DEFAULT_DB_FILENAME
    backend_db_path = root_dir / "storage" / BACKEND_DB_FILENAME
    normalized_run_ids = _normalize_run_ids(run_ids)
    candidates_by_id = {record["run_id"]: record for record in list_managed_runs(root_dir)}

    missing_run_ids = [run_id for run_id in normalized_run_ids if run_id not in candidates_by_id]
    if missing_run_ids:
        raise ValueError(f"Managed imported run ID not found: {', '.join(missing_run_ids)}")

    removed_run_directories: list[Path] = []
    for run_id in normalized_run_ids:
        raw_run_dir = candidates_by_id[run_id].get("run_dir")
        if not raw_run_dir:
            continue
        run_dir = Path(str(raw_run_dir)).expanduser().resolve()
        if not run_dir.exists():
            continue
        if not _is_managed_run_directory(run_dir):
            raise ValueError(f"Refusing to delete a non-managed run directory: {run_dir}")
        _remove_directory_tree(run_dir, root_dir)
        removed_run_directories.append(run_dir)

    removed_cli_experiments = 0
    removed_cli_figures = 0
    removed_cli_comments = 0
    removed_cli_decision_logs = 0
    if cli_db_path.exists():
        with sqlite3.connect(cli_db_path) as connection:
            for run_id in normalized_run_ids:
                removed_cli_figures += connection.execute(
                    "DELETE FROM figures WHERE run_id = ?",
                    (run_id,),
                ).rowcount
                removed_cli_comments += connection.execute(
                    "DELETE FROM comments WHERE run_id = ?",
                    (run_id,),
                ).rowcount
                removed_cli_experiments += connection.execute(
                    "DELETE FROM experiments WHERE run_id = ?",
                    (run_id,),
                ).rowcount
            removed_cli_decision_logs = _delete_related_decision_logs(connection, normalized_run_ids)
            connection.commit()

    removed_backend_experiments = 0
    removed_backend_metrics = 0
    if backend_db_path.exists():
        with sqlite3.connect(backend_db_path) as connection:
            for run_id in normalized_run_ids:
                removed_backend_metrics += connection.execute(
                    "DELETE FROM experiment_metrics WHERE experiment_id = ?",
                    (run_id,),
                ).rowcount
                removed_backend_experiments += connection.execute(
                    "DELETE FROM experiments WHERE id = ?",
                    (run_id,),
                ).rowcount
            connection.commit()

    summary = ManagedRunCleanupSummary(
        project_root=root_dir,
        run_ids=normalized_run_ids,
        removed_run_directories=removed_run_directories,
        removed_cli_experiments=removed_cli_experiments,
        removed_cli_figures=removed_cli_figures,
        removed_cli_comments=removed_cli_comments,
        removed_cli_decision_logs=removed_cli_decision_logs,
        removed_backend_experiments=removed_backend_experiments,
        removed_backend_metrics=removed_backend_metrics,
    )
    return _format_managed_run_cleanup_summary(summary)


def list_managed_datasets(project_root: Path | None = None) -> list[dict[str, Any]]:
    """Return datasets collected from managed databases."""

    root_dir = get_project_root(project_root)
    cli_db_path = root_dir / "storage" / DEFAULT_DB_FILENAME
    backend_db_path = root_dir / "storage" / BACKEND_DB_FILENAME
    merged: dict[str, dict[str, Any]] = {}

    for record in _read_cli_datasets(cli_db_path):
        file_path = _safe_optional_file(record["file_path"])
        _merge_managed_dataset(
            merged,
            record["data_id"],
            dataset_name=record["dataset_name"],
            file_path=file_path,
            source="cli_db",
            created_at=record["created_at"],
            managed_file=_is_managed_dataset_file(file_path, root_dir),
        )

    for record in _read_backend_datasets(backend_db_path):
        file_path = _safe_optional_file(record["file_path"])
        _merge_managed_dataset(
            merged,
            record["data_id"],
            dataset_name=record["dataset_name"],
            file_path=file_path,
            source="backend_db",
            created_at=record["created_at"],
            managed_file=_is_managed_dataset_file(file_path, root_dir),
        )

    candidates = sorted(
        (
            ManagedDatasetCandidate(
                data_id=data_id,
                dataset_name=str(payload["dataset_name"]),
                file_path=payload["file_path"],
                sources=tuple(payload["sources"]),
                created_at=payload["created_at"],
                managed_file=bool(payload["managed_file"]),
            )
            for data_id, payload in merged.items()
        ),
        key=lambda candidate: (
            candidate.created_at is None,
            candidate.created_at or "",
            candidate.data_id,
        ),
        reverse=True,
    )
    return [candidate.to_dict() for candidate in candidates]


def render_managed_datasets(project_root: Path | None = None, *, json_output: bool = False) -> str:
    """Render managed datasets for CLI or script consumption."""

    records = list_managed_datasets(project_root)
    if json_output:
        return json.dumps(records, ensure_ascii=False, indent=2)
    if not records:
        return "No managed datasets found."

    lines = ["Managed datasets:"]
    for index, record in enumerate(records, start=1):
        file_scope = "managed_file" if record["managed_file"] else "external_file"
        lines.append(
            f"{index}. {record['data_id']} | {record['dataset_name']} | "
            f"file: {record['file_path'] or '-'} | scope: {file_scope}"
        )
    return "\n".join(lines)


def cleanup_managed_datasets(
    data_ids: list[str] | tuple[str, ...],
    project_root: Path | None = None,
) -> str:
    """Delete selected datasets from managed databases and managed upload files."""

    root_dir = get_project_root(project_root)
    cli_db_path = root_dir / "storage" / DEFAULT_DB_FILENAME
    backend_db_path = root_dir / "storage" / BACKEND_DB_FILENAME
    normalized_data_ids = _normalize_data_ids(data_ids)
    candidates_by_id = {record["data_id"]: record for record in list_managed_datasets(root_dir)}

    missing_data_ids = [data_id for data_id in normalized_data_ids if data_id not in candidates_by_id]
    if missing_data_ids:
        raise ValueError(f"Managed dataset ID not found: {', '.join(missing_data_ids)}")

    references = _collect_dataset_references(root_dir, normalized_data_ids)
    if references:
        details = "; ".join(
            f"{data_id} -> {', '.join(run_ids)}"
            for data_id, run_ids in sorted(references.items())
        )
        raise ValueError(
            "These datasets are still referenced by experiments. Please clean those runs first: "
            + details
        )

    removed_managed_files: list[Path] = []
    retained_external_files: list[Path] = []
    seen_paths: set[Path] = set()
    for data_id in normalized_data_ids:
        raw_file_path = candidates_by_id[data_id].get("file_path")
        if not raw_file_path:
            continue
        file_path = Path(str(raw_file_path)).expanduser().resolve()
        if file_path in seen_paths:
            continue
        seen_paths.add(file_path)
        if _is_managed_dataset_file(file_path, root_dir):
            if file_path.exists():
                _remove_file(file_path, root_dir)
                removed_managed_files.append(file_path)
        else:
            retained_external_files.append(file_path)

    removed_cli_datasets = 0
    if cli_db_path.exists():
        with sqlite3.connect(cli_db_path) as connection:
            for data_id in normalized_data_ids:
                removed_cli_datasets += connection.execute(
                    "DELETE FROM datasets WHERE data_id = ?",
                    (data_id,),
                ).rowcount
            connection.commit()

    removed_backend_datasets = 0
    if backend_db_path.exists():
        with sqlite3.connect(backend_db_path) as connection:
            for data_id in normalized_data_ids:
                removed_backend_datasets += connection.execute(
                    "DELETE FROM datasets WHERE id = ?",
                    (data_id,),
                ).rowcount
            connection.commit()

    summary = ManagedDatasetCleanupSummary(
        project_root=root_dir,
        data_ids=normalized_data_ids,
        removed_cli_datasets=removed_cli_datasets,
        removed_backend_datasets=removed_backend_datasets,
        removed_managed_files=removed_managed_files,
        retained_external_files=retained_external_files,
    )
    return _format_managed_dataset_cleanup_summary(summary)


def _remove_file(file_path: Path, project_root: Path) -> None:
    """Delete one managed file after validating its scope."""

    resolved_path = file_path.resolve()
    if not resolved_path.is_relative_to(project_root):
        raise ValueError(f"Refusing to delete a file outside the project root: {resolved_path}")
    if not resolved_path.is_file():
        raise ValueError(f"Expected a file but found something else: {resolved_path}")
    try:
        resolved_path.unlink()
    except PermissionError as exc:
        raise ValueError(
            "Could not delete this file because another program is still using it: "
            f"{resolved_path}. Please close the backend, frontend, SQLite viewers, "
            "or any Python process using this workspace, then try again."
        ) from exc


def _remove_directory_tree(directory: Path, project_root: Path) -> None:
    """Delete one managed directory tree after validating its scope."""

    resolved_path = directory.resolve()
    if not resolved_path.is_relative_to(project_root):
        raise ValueError(f"Refusing to delete a directory outside the project root: {resolved_path}")
    if not resolved_path.is_dir():
        raise ValueError(f"Expected a directory but found something else: {resolved_path}")
    try:
        shutil.rmtree(resolved_path)
    except PermissionError as exc:
        raise ValueError(
            "Could not delete this directory because another program is still using files inside it: "
            f"{resolved_path}. Please close the backend, frontend, file preview tools, "
            "or any Python process using this workspace, then try again."
        ) from exc


def _is_managed_run_directory(path: Path) -> bool:
    """Return whether a path looks like one imported experiment run directory."""

    return path.is_dir() and path.name.startswith("RUN_")


def _normalize_scopes(scopes: list[str] | tuple[str, ...] | None) -> tuple[str, ...]:
    """Validate and normalize reset scopes."""

    if not scopes:
        return MANAGED_RESET_SCOPES

    normalized: list[str] = []
    for raw_scope in scopes:
        scope = str(raw_scope).strip().lower()
        if scope not in MANAGED_RESET_SCOPES:
            allowed = ", ".join(MANAGED_RESET_SCOPES)
            raise ValueError(f"Unsupported reset scope '{raw_scope}'. Allowed values: {allowed}")
        if scope not in normalized:
            normalized.append(scope)
    return tuple(normalized)


def _normalize_run_ids(run_ids: list[str] | tuple[str, ...]) -> tuple[str, ...]:
    """Validate and normalize selected run IDs."""

    normalized: list[str] = []
    for raw_run_id in run_ids:
        run_id = str(raw_run_id).strip()
        if not run_id:
            continue
        if run_id not in normalized:
            normalized.append(run_id)
    if not normalized:
        raise ValueError("At least one managed imported run ID is required.")
    return tuple(normalized)


def _normalize_data_ids(data_ids: list[str] | tuple[str, ...]) -> tuple[str, ...]:
    """Validate and normalize selected dataset IDs."""

    normalized: list[str] = []
    for raw_data_id in data_ids:
        data_id = str(raw_data_id).strip()
        if not data_id:
            continue
        if data_id not in normalized:
            normalized.append(data_id)
    if not normalized:
        raise ValueError("At least one managed dataset ID is required.")
    return tuple(normalized)


def _read_cli_runs(db_path: Path) -> list[dict[str, Any]]:
    """Read managed runs from the CLI database if it exists."""

    if not db_path.exists():
        return []
    rows = _read_rows(
        db_path,
        "SELECT run_id, experiment_name, data_id, config_path, imported_at "
        "FROM experiments ORDER BY imported_at DESC, run_id DESC",
    )
    records: list[dict[str, Any]] = []
    for row in rows:
        config_path = Path(str(row["config_path"])).expanduser().resolve()
        records.append(
            {
                "run_id": str(row["run_id"]),
                "experiment_name": str(row["experiment_name"]),
                "dataset_id": str(row["data_id"]),
                "run_dir": str(config_path.parent),
                "imported_at": str(row["imported_at"]),
            }
        )
    return records


def _read_backend_runs(db_path: Path) -> list[dict[str, Any]]:
    """Read managed runs from the backend database if it exists."""

    if not db_path.exists():
        return []
    rows = _read_rows(
        db_path,
        "SELECT id, name, dataset_id, experiment_path, imported_at "
        "FROM experiments ORDER BY imported_at DESC, id DESC",
    )
    return [
        {
            "run_id": str(row["id"]),
            "experiment_name": str(row["name"]),
            "dataset_id": str(row["dataset_id"]),
            "run_dir": str(Path(str(row["experiment_path"])).expanduser().resolve()),
            "imported_at": str(row["imported_at"]),
        }
        for row in rows
    ]


def _read_cli_datasets(db_path: Path) -> list[dict[str, Any]]:
    """Read managed datasets from the CLI database if it exists."""

    if not db_path.exists():
        return []
    rows = _read_rows(
        db_path,
        "SELECT data_id, file_name, file_path, created_at "
        "FROM datasets ORDER BY created_at DESC, data_id DESC",
    )
    return [
        {
            "data_id": str(row["data_id"]),
            "dataset_name": str(row["file_name"]),
            "file_path": str(row["file_path"]),
            "created_at": str(row["created_at"]),
        }
        for row in rows
    ]


def _read_backend_datasets(db_path: Path) -> list[dict[str, Any]]:
    """Read managed datasets from the backend database if it exists."""

    if not db_path.exists():
        return []
    rows = _read_rows(
        db_path,
        "SELECT id, name, file_path, registered_at "
        "FROM datasets ORDER BY registered_at DESC, id DESC",
    )
    return [
        {
            "data_id": str(row["id"]),
            "dataset_name": str(row["name"]),
            "file_path": str(row["file_path"]),
            "created_at": str(row["registered_at"]),
        }
        for row in rows
    ]


def _read_rows(db_path: Path, query: str, parameters: tuple[Any, ...] = ()) -> list[sqlite3.Row]:
    """Execute one read-only SQLite query and return rows."""

    with sqlite3.connect(db_path) as connection:
        connection.row_factory = sqlite3.Row
        return connection.execute(query, parameters).fetchall()


def _merge_managed_run(
    merged: dict[str, dict[str, Any]],
    run_id: str,
    *,
    experiment_name: str,
    dataset_id: str,
    run_dir: Path | None,
    source: str,
    imported_at: str | None,
) -> None:
    """Merge one source-specific run record into the unified view."""

    payload = merged.setdefault(
        run_id,
        {
            "experiment_name": experiment_name,
            "dataset_id": dataset_id,
            "run_dir": run_dir,
            "sources": [],
            "imported_at": imported_at,
        },
    )
    if source not in payload["sources"]:
        payload["sources"].append(source)
    if payload.get("experiment_name") in ("", run_id) and experiment_name:
        payload["experiment_name"] = experiment_name
    if payload.get("dataset_id") in ("", "-") and dataset_id:
        payload["dataset_id"] = dataset_id
    if payload.get("run_dir") is None and run_dir is not None:
        payload["run_dir"] = run_dir
    if payload.get("imported_at") is None and imported_at is not None:
        payload["imported_at"] = imported_at


def _merge_managed_dataset(
    merged: dict[str, dict[str, Any]],
    data_id: str,
    *,
    dataset_name: str,
    file_path: Path | None,
    source: str,
    created_at: str | None,
    managed_file: bool,
) -> None:
    """Merge one source-specific dataset record into the unified view."""

    payload = merged.setdefault(
        data_id,
        {
            "dataset_name": dataset_name,
            "file_path": file_path,
            "sources": [],
            "created_at": created_at,
            "managed_file": managed_file,
        },
    )
    if source not in payload["sources"]:
        payload["sources"].append(source)
    if payload.get("dataset_name") in ("", data_id) and dataset_name:
        payload["dataset_name"] = dataset_name
    if payload.get("file_path") is None and file_path is not None:
        payload["file_path"] = file_path
    if payload.get("created_at") is None and created_at is not None:
        payload["created_at"] = created_at
    if managed_file:
        payload["managed_file"] = True


def _safe_optional_directory(raw_path: str | Path | None) -> Path | None:
    """Resolve one optional directory path for display and cleanup."""

    if raw_path in (None, ""):
        return None
    return Path(str(raw_path)).expanduser().resolve()


def _safe_optional_file(raw_path: str | Path | None) -> Path | None:
    """Resolve one optional file path for display and cleanup."""

    if raw_path in (None, ""):
        return None
    return Path(str(raw_path)).expanduser().resolve()


def _is_managed_dataset_file(file_path: Path | None, project_root: Path) -> bool:
    """Return whether one dataset file lives under managed uploads/datasets."""

    if file_path is None:
        return False
    managed_root = (project_root / "storage" / "uploads" / "datasets").resolve()
    try:
        return file_path.resolve().is_relative_to(managed_root)
    except ValueError:
        return False


def _collect_dataset_references(
    project_root: Path,
    data_ids: tuple[str, ...],
) -> dict[str, list[str]]:
    """Return experiment references that still point to the selected datasets."""

    references: dict[str, set[str]] = {data_id: set() for data_id in data_ids}
    cli_db_path = project_root / "storage" / DEFAULT_DB_FILENAME
    backend_db_path = project_root / "storage" / BACKEND_DB_FILENAME
    placeholders = ", ".join("?" for _ in data_ids)

    if cli_db_path.exists():
        rows = _read_rows(
            cli_db_path,
            f"SELECT data_id, run_id FROM experiments WHERE data_id IN ({placeholders})",
            data_ids,
        )
        for row in rows:
            references[str(row["data_id"])].add(str(row["run_id"]))

    if backend_db_path.exists():
        rows = _read_rows(
            backend_db_path,
            f"SELECT dataset_id, id FROM experiments WHERE dataset_id IN ({placeholders})",
            data_ids,
        )
        for row in rows:
            references[str(row["dataset_id"])].add(str(row["id"]))

    return {
        data_id: sorted(run_ids)
        for data_id, run_ids in references.items()
        if run_ids
    }


def _delete_related_decision_logs(connection: sqlite3.Connection, run_ids: tuple[str, ...]) -> int:
    """Delete decision-log rows that explicitly mention the removed run IDs."""

    existing_tables = {
        str(row[0])
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        ).fetchall()
    }
    if "decision_logs" not in existing_tables:
        return 0

    rows = connection.execute(
        "SELECT decision_id, related_experiment_ids FROM decision_logs"
    ).fetchall()
    decision_ids_to_delete: list[str] = []
    for decision_id, related_experiment_ids in rows:
        tokens = {
            token
            for token in re.split(r"[\s,;|]+", str(related_experiment_ids or "").strip())
            if token
        }
        if tokens.intersection(run_ids):
            decision_ids_to_delete.append(str(decision_id))

    removed_count = 0
    for decision_id in decision_ids_to_delete:
        removed_count += connection.execute(
            "DELETE FROM decision_logs WHERE decision_id = ?",
            (decision_id,),
        ).rowcount
    return removed_count


def _format_reset_summary(summary: WorkspaceResetSummary) -> str:
    """Render a teammate-readable reset summary."""

    lines = [
        "Workspace reset completed.",
        f"project_root: {summary.project_root}",
        "selected_scopes: " + ", ".join(summary.selected_scopes),
        f"removed_databases: {len(summary.removed_databases)}",
        f"removed_upload_directories: {len(summary.removed_directories)}",
        f"removed_imported_runs: {len(summary.removed_run_directories)}",
    ]
    if summary.recreated_directories:
        lines.append(
            "recreated_directories: "
            + ", ".join(str(directory) for directory in summary.recreated_directories)
        )
    if summary.removed_databases:
        lines.append(
            "database_files: "
            + ", ".join(str(path) for path in summary.removed_databases)
        )
    if summary.removed_directories:
        lines.append(
            "deleted_directories: "
            + ", ".join(str(path) for path in summary.removed_directories)
        )
    if summary.removed_run_directories:
        lines.append(
            "deleted_run_directories: "
            + ", ".join(str(path) for path in summary.removed_run_directories)
        )
    return "\n".join(lines)


def _format_managed_run_cleanup_summary(summary: ManagedRunCleanupSummary) -> str:
    """Render a teammate-readable targeted-run cleanup summary."""

    lines = [
        "Managed imported run cleanup completed.",
        f"project_root: {summary.project_root}",
        "run_ids: " + ", ".join(summary.run_ids),
        f"removed_run_directories: {len(summary.removed_run_directories)}",
        f"removed_cli_experiments: {summary.removed_cli_experiments}",
        f"removed_cli_figures: {summary.removed_cli_figures}",
        f"removed_cli_comments: {summary.removed_cli_comments}",
        f"removed_cli_decision_logs: {summary.removed_cli_decision_logs}",
        f"removed_backend_experiments: {summary.removed_backend_experiments}",
        f"removed_backend_metrics: {summary.removed_backend_metrics}",
    ]
    if summary.removed_run_directories:
        lines.append(
            "deleted_run_directories: "
            + ", ".join(str(path) for path in summary.removed_run_directories)
        )
    return "\n".join(lines)


def _format_managed_dataset_cleanup_summary(summary: ManagedDatasetCleanupSummary) -> str:
    """Render a teammate-readable targeted-dataset cleanup summary."""

    lines = [
        "Managed dataset cleanup completed.",
        f"project_root: {summary.project_root}",
        "data_ids: " + ", ".join(summary.data_ids),
        f"removed_cli_datasets: {summary.removed_cli_datasets}",
        f"removed_backend_datasets: {summary.removed_backend_datasets}",
        f"removed_managed_files: {len(summary.removed_managed_files)}",
        f"retained_external_files: {len(summary.retained_external_files)}",
    ]
    if summary.removed_managed_files:
        lines.append(
            "deleted_dataset_files: "
            + ", ".join(str(path) for path in summary.removed_managed_files)
        )
    if summary.retained_external_files:
        lines.append(
            "retained_external_dataset_files: "
            + ", ".join(str(path) for path in summary.retained_external_files)
        )
    return "\n".join(lines)
