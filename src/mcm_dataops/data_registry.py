"""Dataset registration and comparison logic."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from mcm_dataops.database import (
    fetch_recommended_dataset,
    fetch_dataset_by_id,
    fetch_dataset_by_sha256,
    generate_sequential_id,
    insert_dataset,
    list_datasets as fetch_datasets,
    update_dataset_status,
)
from mcm_dataops.utils import (
    compute_sha256,
    current_timestamp,
    format_table,
    json_dumps,
    json_loads,
    load_tabular_data,
    truncate_text,
)


def register_data(
    file_path: Path,
    target_column: str | None = None,
    notes: str | None = None,
    project_root: Path | None = None,
) -> str:
    """Register one dataset file into SQLite."""

    source_path = file_path.resolve()
    file_hash = compute_sha256(source_path)
    existing = fetch_dataset_by_sha256(file_hash, project_root)
    if existing is not None:
        _raise_if_locked_dataset_change_attempted(
            existing,
            target_column=target_column,
            notes=notes,
        )
        return _format_dataset_summary(
            existing,
            title="Dataset already registered. No new record created.",
        )

    dataframe = load_tabular_data(source_path)
    column_names = [str(column) for column in dataframe.columns.tolist()]

    if target_column and target_column not in column_names:
        raise ValueError(
            f"Target column '{target_column}' was not found in the dataset columns: "
            f"{', '.join(column_names)}"
        )

    missing_summary = {
        str(column): int(value) for column, value in dataframe.isna().sum().items()
    }
    rows, columns = dataframe.shape
    record = {
        "data_id": generate_sequential_id("DATA", "datasets", "data_id", project_root),
        "file_name": source_path.name,
        "file_path": str(source_path),
        "sha256": file_hash,
        "rows": int(rows),
        "columns": int(columns),
        "column_names": json_dumps(column_names),
        "missing_summary": json_dumps(missing_summary),
        "duplicate_rows": int(dataframe.duplicated().sum()),
        "target_column": target_column,
        "notes": notes,
        "status": "draft",
        "status_reason": None,
        "created_at": current_timestamp(),
    }
    insert_dataset(record, project_root)
    return _format_dataset_summary(record, title="Dataset registered successfully.")


def list_data(project_root: Path | None = None) -> str:
    """Return a plain-text dataset table."""

    records = fetch_datasets(project_root)
    if not records:
        return "No datasets registered yet."

    rows = [
        {
            "data_id": record["data_id"],
            "file_name": truncate_text(record["file_name"], max_length=28),
            "rows": record["rows"],
            "columns": record["columns"],
            "status": record.get("status", "draft"),
            "target_column": truncate_text(record["target_column"], max_length=18),
            "created_at": record["created_at"],
            "notes": truncate_text(record["notes"], max_length=28),
        }
        for record in records
    ]
    table = format_table(
        rows,
        [
            ("data_id", "data_id"),
            ("file_name", "file_name"),
            ("rows", "rows"),
            ("columns", "columns"),
            ("status", "status"),
            ("target_column", "target_column"),
            ("created_at", "created_at"),
            ("notes", "notes"),
        ],
    )
    return f"Registered datasets:\n{table}"


def lock_data_version(data_id: str, project_root: Path | None = None) -> str:
    """Mark one dataset version as locked/recommended."""

    record = update_dataset_status(data_id, "locked", project_root=project_root)
    return _format_dataset_summary(record, title="Dataset locked successfully.")


def deprecate_data_version(
    data_id: str,
    reason: str,
    project_root: Path | None = None,
) -> str:
    """Mark one dataset version as deprecated with an explicit reason."""

    record = update_dataset_status(
        data_id,
        "deprecated",
        reason=reason,
        project_root=project_root,
    )
    return _format_dataset_summary(record, title="Dataset deprecated successfully.")


def get_recommended_data_version(project_root: Path | None = None) -> dict[str, Any] | None:
    """Return the currently recommended dataset record, if any."""

    return fetch_recommended_dataset(project_root)


def diff_data_versions(
    data_id_1: str,
    data_id_2: str,
    project_root: Path | None = None,
) -> str:
    """Compare two registered datasets."""

    first = fetch_dataset_by_id(data_id_1, project_root)
    second = fetch_dataset_by_id(data_id_2, project_root)

    if first is None:
        raise ValueError(f"Dataset ID not found: {data_id_1}")
    if second is None:
        raise ValueError(f"Dataset ID not found: {data_id_2}")

    first_columns = json_loads(first["column_names"], default=[]) or []
    second_columns = json_loads(second["column_names"], default=[]) or []
    first_missing = json_loads(first["missing_summary"], default={}) or {}
    second_missing = json_loads(second["missing_summary"], default={}) or {}

    second_column_set = set(second_columns)
    first_column_set = set(first_columns)

    added_columns = [column for column in second_columns if column not in first_column_set]
    removed_columns = [column for column in first_columns if column not in second_column_set]

    changed_missing = _build_missing_diff(first_missing, second_missing)

    lines = [
        f"Dataset diff: {data_id_1} -> {data_id_2}",
        f"Rows: {first['rows']} -> {second['rows']} (delta {int(second['rows']) - int(first['rows'])})",
        (
            f"Columns: {first['columns']} -> {second['columns']} "
            f"(delta {int(second['columns']) - int(first['columns'])})"
        ),
        f"Added columns: {_format_list(added_columns)}",
        f"Removed columns: {_format_list(removed_columns)}",
        f"Missing value changes: {changed_missing}",
        (
            "Target column: "
            f"{first.get('target_column') or '-'} vs {second.get('target_column') or '-'} "
            f"({'same' if first.get('target_column') == second.get('target_column') else 'different'})"
        ),
        (
            f"SHA256: {'same' if first['sha256'] == second['sha256'] else 'different'}"
        ),
    ]
    return "\n".join(lines)


def _build_missing_diff(
    first_missing: dict[str, Any],
    second_missing: dict[str, Any],
) -> str:
    """Build a readable missing-value diff string."""

    changed_parts: list[str] = []
    ordered_columns = list(dict.fromkeys([*first_missing.keys(), *second_missing.keys()]))

    for column in ordered_columns:
        before = int(first_missing.get(column, 0))
        after = int(second_missing.get(column, 0))
        if before != after:
            changed_parts.append(f"{column}: {before} -> {after}")

    if not changed_parts:
        return "no changes"
    return "; ".join(changed_parts)


def _format_list(items: list[str]) -> str:
    """Format a list for plain-text summaries."""

    if not items:
        return "-"
    return ", ".join(items)


def _format_dataset_summary(record: dict[str, Any], title: str) -> str:
    """Render a one-dataset registration summary."""

    column_names = json_loads(record.get("column_names"), default=[]) or []
    missing_summary = json_loads(record.get("missing_summary"), default={}) or {}
    missing_preview = ", ".join(
        f"{key}={value}" for key, value in list(missing_summary.items())[:6]
    )
    if len(missing_summary) > 6:
        missing_preview += ", ..."

    lines = [
        title,
        f"data_id: {record['data_id']}",
        f"file_name: {record['file_name']}",
        f"file_path: {record['file_path']}",
        f"sha256: {record['sha256']}",
        f"rows: {record['rows']}",
        f"columns: {record['columns']}",
        f"column_names: {', '.join(column_names)}",
        f"duplicate_rows: {record['duplicate_rows']}",
        f"target_column: {record.get('target_column') or '-'}",
        f"notes: {record.get('notes') or '-'}",
        f"status: {record.get('status') or 'draft'}",
        f"status_reason: {record.get('status_reason') or '-'}",
        f"created_at: {record['created_at']}",
        f"missing_summary: {missing_preview or '-'}",
    ]
    return "\n".join(lines)


def _raise_if_locked_dataset_change_attempted(
    existing: dict[str, Any],
    *,
    target_column: str | None,
    notes: str | None,
) -> None:
    """Block ambiguous updates against a locked dataset record."""

    if existing.get("status") != "locked":
        return

    attempted_changes: list[str] = []
    if target_column is not None and target_column != existing.get("target_column"):
        attempted_changes.append(
            f"target_column {existing.get('target_column') or '-'} -> {target_column or '-'}"
        )
    if notes is not None and notes != existing.get("notes"):
        attempted_changes.append(
            f"notes {existing.get('notes') or '-'} -> {notes or '-'}"
        )

    if not attempted_changes:
        return

    raise ValueError(
        "Locked dataset records cannot be modified silently. "
        f"Dataset {existing['data_id']} is locked, but a duplicate registration attempted to change: "
        + "; ".join(attempted_changes)
    )
