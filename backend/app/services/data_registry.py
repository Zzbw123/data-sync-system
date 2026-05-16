"""Dataset registration service for CSV and Excel files."""

from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import pandas as pd

from app.core.config import DATA_UPLOADS_DIR
from app.core.database import (
    current_timestamp,
    generate_text_id,
    get_connection,
    row_to_dict,
    rows_to_dicts,
)
from app.utils.hashing import compute_sha256
from app.utils.paths import ensure_supported_table_file, resolve_existing_file


def register_dataset(
    file_path: str | Path,
    name: str | None = None,
    note: str | None = None,
) -> dict[str, Any]:
    """Register one dataset file as a new data version when needed."""

    source_path = resolve_existing_file(file_path)
    ensure_supported_table_file(source_path)
    file_hash = compute_sha256(source_path)

    existing_same_hash = fetch_dataset_by_hash(file_hash)
    if existing_same_hash is not None:
        existing_same_hash["created"] = False
        existing_same_hash["message"] = (
            "这个文件内容已经登记过，hash 一致，本次未重复创建数据版本。"
        )
        existing_same_hash["hash_status"] = "consistent"
        return existing_same_hash

    previous_same_path = fetch_latest_dataset_by_path(source_path)
    dataframe = _load_table(source_path)
    columns = [str(column) for column in dataframe.columns.tolist()]
    rows_count, columns_count = dataframe.shape
    record = {
        "id": generate_text_id("DATA", "datasets"),
        "name": (name or source_path.stem).strip(),
        "file_path": str(source_path),
        "file_type": source_path.suffix.lower().lstrip("."),
        "file_hash": file_hash,
        "rows_count": int(rows_count),
        "columns_count": int(columns_count),
        "columns_json": json.dumps(columns, ensure_ascii=False),
        "registered_at": current_timestamp(),
        "note": note,
    }
    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO datasets (
                id, name, file_path, file_type, file_hash, rows_count,
                columns_count, columns_json, registered_at, note
            ) VALUES (
                :id, :name, :file_path, :file_type, :file_hash, :rows_count,
                :columns_count, :columns_json, :registered_at, :note
            )
            """,
            record,
        )
        connection.commit()

    record["created"] = True
    if previous_same_path is None:
        record["message"] = "数据版本登记成功。"
        record["hash_status"] = "new"
    else:
        record["message"] = (
            "同一路径已有旧数据版本，但当前文件 hash 已变化，已登记为新的数据版本。"
        )
        record["hash_status"] = "changed"
        record["previous_dataset_id"] = previous_same_path["id"]
    return record


def register_uploaded_dataset(
    upload_stream,
    original_filename: str,
    *,
    name: str | None = None,
    note: str | None = None,
) -> dict[str, Any]:
    """Persist one uploaded dataset file, then register it as a data version."""

    uploaded_path = save_uploaded_dataset_file(upload_stream, original_filename)
    try:
        record = register_dataset(uploaded_path, name=name, note=note)
    except Exception:
        if uploaded_path.exists():
            uploaded_path.unlink(missing_ok=True)
        raise

    if record.get("created") is False and uploaded_path.exists():
        uploaded_path.unlink(missing_ok=True)
        record["message"] = (
            f"{record.get('message', '这个文件内容已经登记过。')} 上传副本未重复保留。"
        )
    return record


def save_uploaded_dataset_file(upload_stream, original_filename: str) -> Path:
    """Save one uploaded dataset into the managed storage area."""

    if not original_filename or not original_filename.strip():
        raise ValueError("上传失败：文件名为空，请重新选择 CSV 或 Excel 文件。")

    safe_name = _build_safe_upload_name(original_filename)
    target_dir = DATA_UPLOADS_DIR / datetime.now().strftime("%Y%m%d")
    target_dir.mkdir(parents=True, exist_ok=True)
    target_path = target_dir / safe_name

    with target_path.open("wb") as handle:
        shutil.copyfileobj(upload_stream, handle)

    ensure_supported_table_file(target_path)
    return target_path.resolve()


def list_datasets() -> list[dict[str, Any]]:
    """Return all registered datasets."""

    with get_connection() as connection:
        rows = connection.execute(
            "SELECT * FROM datasets ORDER BY registered_at DESC, id DESC"
        ).fetchall()
    return [_with_columns(row) for row in rows_to_dicts(rows)]


def get_dataset(dataset_id: str) -> dict[str, Any]:
    """Return one dataset or fail clearly."""

    with get_connection() as connection:
        row = connection.execute("SELECT * FROM datasets WHERE id = ?", (dataset_id,)).fetchone()
    record = row_to_dict(row)
    if record is None:
        raise ValueError(f"没有找到数据版本：{dataset_id}")
    return _with_columns(record)


def get_dataset_file_path(dataset_id: str) -> Path:
    """Return the registered dataset file path for browser download."""

    dataset = get_dataset(dataset_id)
    file_path = Path(str(dataset["file_path"])).expanduser().resolve()
    if not file_path.is_file():
        raise FileNotFoundError(f"数据文件不存在，可能被移动或删除：{file_path}")
    return file_path


def fetch_dataset_by_hash(file_hash: str) -> dict[str, Any] | None:
    """Return a dataset by file hash."""

    with get_connection() as connection:
        row = connection.execute("SELECT * FROM datasets WHERE file_hash = ?", (file_hash,)).fetchone()
    record = row_to_dict(row)
    return _with_columns(record) if record else None


def fetch_latest_dataset_by_path(file_path: Path) -> dict[str, Any] | None:
    """Return the latest dataset registered for one file path."""

    with get_connection() as connection:
        row = connection.execute(
            "SELECT * FROM datasets WHERE file_path = ? ORDER BY registered_at DESC, id DESC LIMIT 1",
            (str(file_path.resolve()),),
        ).fetchone()
    record = row_to_dict(row)
    return _with_columns(record) if record else None


def _load_table(file_path: Path) -> pd.DataFrame:
    """Load CSV or Excel with pandas."""

    try:
        if file_path.suffix.lower() == ".csv":
            return pd.read_csv(file_path)
        if file_path.suffix.lower() == ".xls":
            return pd.read_excel(file_path, engine="xlrd")
        return pd.read_excel(file_path, engine="openpyxl")
    except Exception as exc:
        raise ValueError(
            f"无法读取数据文件，请确认 CSV/Excel 格式是否正确：{file_path}"
        ) from exc


def _with_columns(record: dict[str, Any]) -> dict[str, Any]:
    """Attach decoded column names for API consumers."""

    try:
        columns = json.loads(record.get("columns_json") or "[]")
    except json.JSONDecodeError:
        columns = []
    record["columns"] = columns
    return record


def _build_safe_upload_name(original_filename: str) -> str:
    """Generate a filesystem-safe upload name while keeping the file extension."""

    original_path = Path(original_filename)
    suffix = original_path.suffix.lower()
    stem = original_path.stem.strip() or "dataset"
    safe_stem = "".join(
        character if character.isalnum() or character in ("-", "_") else "_"
        for character in stem
    ).strip("_") or "dataset"
    unique_code = uuid4().hex[:8]
    return f"{safe_stem}_{unique_code}{suffix}"
