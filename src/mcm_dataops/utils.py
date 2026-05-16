"""Shared utility helpers."""

from __future__ import annotations

import json
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

SUPPORTED_DATA_EXTENSIONS = {".csv", ".xlsx", ".xls"}


def resolve_existing_file(file_path: Path) -> Path:
    """Resolve a user-supplied file path and ensure it exists."""

    candidate = file_path.expanduser()
    if not candidate.exists():
        raise FileNotFoundError(f"File not found: {candidate}")
    if not candidate.is_file():
        raise IsADirectoryError(f"Expected a file path, but got a directory: {candidate}")
    return candidate.resolve()


def resolve_existing_directory(directory: Path) -> Path:
    """Resolve a user-supplied directory path and ensure it exists."""

    candidate = directory.expanduser()
    if not candidate.exists():
        raise FileNotFoundError(f"Directory not found: {candidate}")
    if not candidate.is_dir():
        raise NotADirectoryError(f"Expected a directory path, but got a file: {candidate}")
    return candidate.resolve()


def compute_sha256(file_path: Path) -> str:
    """Compute the SHA256 digest for a file."""

    digest = sha256()
    with file_path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_tabular_data(file_path: Path) -> pd.DataFrame:
    """Load a CSV or Excel file into a DataFrame."""

    suffix = file_path.suffix.lower()
    if suffix not in SUPPORTED_DATA_EXTENSIONS:
        supported = ", ".join(sorted(SUPPORTED_DATA_EXTENSIONS))
        raise ValueError(
            f"Unsupported data file type: {file_path.suffix or '<no extension>'}. "
            f"Supported types: {supported}"
        )

    try:
        if suffix == ".csv":
            return pd.read_csv(file_path)
        if suffix == ".xls":
            return pd.read_excel(file_path, engine="xlrd")
        return pd.read_excel(file_path, engine="openpyxl")
    except Exception as exc:  # pragma: no cover - pandas provides rich exceptions already
        raise ValueError(f"Failed to read tabular data file: {file_path}") from exc


def current_timestamp() -> str:
    """Return the current local timestamp with second precision."""

    return datetime.now().isoformat(timespec="seconds")


def json_dumps(data: Any) -> str:
    """Serialize Python data to a JSON string."""

    return json.dumps(data, ensure_ascii=False, sort_keys=True)


def json_loads(payload: str | None, *, default: Any = None) -> Any:
    """Deserialize a JSON string with a fallback default."""

    if payload in (None, ""):
        return default
    return json.loads(payload)


def load_json_file(file_path: Path) -> Any:
    """Read and parse a JSON file."""

    try:
        with file_path.open("r", encoding="utf-8") as handle:
            return json.load(handle)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON file: {file_path}") from exc
    except OSError as exc:
        raise ValueError(f"Failed to read JSON file: {file_path}") from exc


def load_yaml_file(file_path: Path) -> Any:
    """Read and parse a YAML file."""

    try:
        with file_path.open("r", encoding="utf-8") as handle:
            return yaml.safe_load(handle)
    except yaml.YAMLError as exc:
        raise ValueError(f"Invalid YAML file: {file_path}") from exc
    except OSError as exc:
        raise ValueError(f"Failed to read YAML file: {file_path}") from exc


def write_json_file(file_path: Path, data: Any) -> Path:
    """Write JSON data to disk using UTF-8."""

    file_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with file_path.open("w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2, sort_keys=True)
            handle.write("\n")
    except OSError as exc:
        raise ValueError(f"Failed to write JSON file: {file_path}") from exc
    return file_path


def write_yaml_file(file_path: Path, data: Any) -> Path:
    """Write YAML data to disk using UTF-8."""

    file_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with file_path.open("w", encoding="utf-8") as handle:
            yaml.safe_dump(data, handle, allow_unicode=True, sort_keys=False)
    except OSError as exc:
        raise ValueError(f"Failed to write YAML file: {file_path}") from exc
    return file_path


def write_text_file(file_path: Path, content: str) -> Path:
    """Write plain text to disk using UTF-8."""

    file_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        file_path.write_text(content, encoding="utf-8")
    except OSError as exc:
        raise ValueError(f"Failed to write text file: {file_path}") from exc
    return file_path


def summarize_mapping(mapping: dict[str, Any] | None) -> str:
    """Format a mapping into a compact comma-separated summary."""

    if not mapping:
        return "-"
    parts = [f"{key}={value}" for key, value in mapping.items()]
    return ", ".join(parts)


def truncate_text(value: str | None, max_length: int = 32) -> str:
    """Trim long text for table-like output."""

    if value in (None, ""):
        return "-"
    if len(value) <= max_length:
        return value
    return value[: max_length - 3] + "..."


def format_table(rows: list[dict[str, Any]], columns: list[tuple[str, str]]) -> str:
    """Format a list of dictionaries as a plain-text table."""

    if not rows:
        return ""

    prepared_rows: list[list[str]] = []
    widths = [len(header) for _, header in columns]

    for row in rows:
        prepared_row: list[str] = []
        for index, (key, _) in enumerate(columns):
            value = row.get(key)
            rendered = "-" if value in (None, "") else str(value)
            prepared_row.append(rendered)
            widths[index] = max(widths[index], len(rendered))
        prepared_rows.append(prepared_row)

    header = " | ".join(header.ljust(widths[index]) for index, (_, header) in enumerate(columns))
    separator = "-+-".join("-" * widths[index] for index in range(len(columns)))
    lines = [header, separator]

    for prepared_row in prepared_rows:
        lines.append(
            " | ".join(
                prepared_row[index].ljust(widths[index]) for index in range(len(columns))
            )
        )

    return "\n".join(lines)
