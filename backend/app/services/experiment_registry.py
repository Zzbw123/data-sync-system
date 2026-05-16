"""Experiment import service with simple package validation."""

from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path
from pathlib import PurePosixPath
from typing import Any
from typing import BinaryIO
from uuid import uuid4

import yaml

from app.core.config import EXPERIMENT_UPLOADS_DIR, EXPERIMENTS_DIR
from app.core.database import current_timestamp, generate_text_id, get_connection, row_to_dict, rows_to_dicts
from app.services.data_registry import get_dataset
from app.utils.hashing import compute_sha256
from app.utils.paths import resolve_existing_directory


RESULT_TABLE_CANDIDATES = ("result_table.csv", "results.csv", "predictions.csv")
SUMMARY_CANDIDATES = ("summary.md", "notes.md", "README.md")


def import_experiment(
    experiment_path: str | Path,
    dataset_id: str,
    name: str | None = None,
    note: str | None = None,
) -> dict[str, Any]:
    """Validate, copy, and register one experiment directory."""

    source_dir = resolve_existing_directory(experiment_path)
    dataset = get_dataset(dataset_id)
    validation = validate_experiment_directory(source_dir, dataset)
    if not validation["valid"]:
        details = "；".join(validation["errors"])
        raise ValueError(f"实验目录结构不合法，已停止导入：{details}")

    experiment_id = generate_text_id("RUN", "experiments")
    destination_dir = EXPERIMENTS_DIR / experiment_id
    destination_dir.parent.mkdir(parents=True, exist_ok=True)
    if destination_dir.exists():
        raise ValueError(f"目标实验目录已存在，请稍后重试：{destination_dir}")
    shutil.copytree(source_dir, destination_dir)

    config_path = destination_dir / "config.yaml"
    metrics_path = destination_dir / "metrics.json"
    result_table_path = _find_first_existing(destination_dir, RESULT_TABLE_CANDIDATES)
    figures_dir = destination_dir / "figures" if (destination_dir / "figures").is_dir() else None
    summary_path = _find_first_existing(destination_dir, SUMMARY_CANDIDATES)
    config = _load_yaml(config_path)
    metrics = _load_metrics(metrics_path)
    record = {
        "id": experiment_id,
        "name": (name or config.get("experiment_name") or config.get("name") or source_dir.name).strip(),
        "experiment_path": str(destination_dir.resolve()),
        "dataset_id": dataset_id,
        "config_path": str(config_path.resolve()),
        "result_table_path": str(result_table_path.resolve()) if result_table_path else None,
        "figures_dir": str(figures_dir.resolve()) if figures_dir else None,
        "summary_path": str(summary_path.resolve()) if summary_path else None,
        "imported_at": current_timestamp(),
        "note": note,
    }
    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO experiments (
                id, name, experiment_path, dataset_id, config_path,
                result_table_path, figures_dir, summary_path, imported_at, note
            ) VALUES (
                :id, :name, :experiment_path, :dataset_id, :config_path,
                :result_table_path, :figures_dir, :summary_path, :imported_at, :note
            )
            """,
            record,
        )
        for metric_name, metric_value in metrics.items():
            connection.execute(
                """
                INSERT INTO experiment_metrics (
                    experiment_id, metric_name, metric_value, metric_type
                ) VALUES (?, ?, ?, ?)
                """,
                (
                    experiment_id,
                    str(metric_name),
                    _serialize_metric_value(metric_value),
                    _metric_type(metric_value),
                ),
            )
        connection.commit()

    record["metrics"] = metrics
    record["warnings"] = validation["warnings"]
    record["message"] = "实验导入成功，并已绑定到指定数据版本。"
    return record


def import_uploaded_experiment(
    uploaded_files: list[tuple[str, BinaryIO]],
    dataset_id: str,
    name: str | None = None,
    note: str | None = None,
) -> dict[str, Any]:
    """Persist an uploaded experiment package, then register it."""

    upload_dir = save_uploaded_experiment_files(uploaded_files)
    try:
        experiment_dir = _resolve_uploaded_experiment_root(upload_dir)
        return import_experiment(experiment_dir, dataset_id=dataset_id, name=name, note=note)
    finally:
        shutil.rmtree(upload_dir, ignore_errors=True)


def save_uploaded_experiment_files(uploaded_files: list[tuple[str, BinaryIO]]) -> Path:
    """Save uploaded experiment files into a temporary managed directory."""

    if not uploaded_files:
        raise ValueError("上传失败：请先选择包含 config.yaml 和 metrics.json 的实验目录。")

    target_dir = EXPERIMENT_UPLOADS_DIR / datetime.now().strftime("%Y%m%d") / uuid4().hex[:8]
    target_dir.mkdir(parents=True, exist_ok=True)

    try:
        saved_count = 0
        for original_filename, upload_stream in uploaded_files:
            relative_path = _safe_upload_relative_path(original_filename)
            target_path = target_dir / relative_path
            if target_path.exists():
                raise ValueError(f"上传失败：实验目录中存在重复文件：{relative_path}")

            target_path.parent.mkdir(parents=True, exist_ok=True)
            with target_path.open("wb") as handle:
                shutil.copyfileobj(upload_stream, handle)
            saved_count += 1

        if saved_count == 0:
            raise ValueError("上传失败：没有收到任何实验文件。")
        return target_dir.resolve()
    except Exception:
        shutil.rmtree(target_dir, ignore_errors=True)
        raise


def validate_experiment_directory(experiment_dir: Path, dataset: dict[str, Any]) -> dict[str, Any]:
    """Validate the minimum experiment package shape."""

    errors: list[str] = []
    warnings: list[str] = []
    config_path = experiment_dir / "config.yaml"
    metrics_path = experiment_dir / "metrics.json"
    if not config_path.is_file():
        errors.append("缺少 config.yaml")
    if not metrics_path.is_file():
        errors.append("缺少 metrics.json")

    config: dict[str, Any] = {}
    if config_path.is_file():
        try:
            config = _load_yaml(config_path)
        except ValueError as exc:
            errors.append(str(exc))
    if metrics_path.is_file():
        try:
            _load_metrics(metrics_path)
        except ValueError as exc:
            errors.append(str(exc))

    config_dataset_id = config.get("dataset_id") or config.get("data_id")
    if config_dataset_id and str(config_dataset_id) != str(dataset["id"]):
        errors.append(
            f"config.yaml 中的数据版本 {config_dataset_id} 与本次选择的数据版本 {dataset['id']} 不一致"
        )

    config_hash = config.get("dataset_hash") or config.get("data_hash") or config.get("file_hash")
    if config_hash and str(config_hash) != str(dataset["file_hash"]):
        errors.append("config.yaml 中记录的数据 hash 与已登记数据版本不一致，请先核对实验使用的数据文件")

    result_table_path = _find_first_existing(experiment_dir, RESULT_TABLE_CANDIDATES)
    if result_table_path is None:
        warnings.append("未找到 result_table.csv / results.csv / predictions.csv，仍可导入，但对比证据会较少")
    else:
        result_hash = compute_sha256(result_table_path)
        if result_hash == dataset["file_hash"]:
            warnings.append("结果表 hash 与数据文件 hash 完全相同，请确认没有误把原始数据当作实验结果")

    if not (experiment_dir / "figures").exists():
        warnings.append("未找到 figures 目录，论文图表证据暂为空")
    if _find_first_existing(experiment_dir, SUMMARY_CANDIDATES) is None:
        warnings.append("未找到 summary.md / notes.md / README.md，建议补充实验说明")

    return {"valid": not errors, "errors": errors, "warnings": warnings}


def list_experiments() -> list[dict[str, Any]]:
    """Return imported experiments with their metrics."""

    with get_connection() as connection:
        rows = connection.execute(
            "SELECT * FROM experiments ORDER BY imported_at DESC, id DESC"
        ).fetchall()
    return [_attach_metrics(record) for record in rows_to_dicts(rows)]


def get_experiment(experiment_id: str) -> dict[str, Any]:
    """Return one experiment with metrics."""

    with get_connection() as connection:
        row = connection.execute("SELECT * FROM experiments WHERE id = ?", (experiment_id,)).fetchone()
    record = row_to_dict(row)
    if record is None:
        raise ValueError(f"没有找到实验：{experiment_id}")
    return _attach_metrics(record)


def get_experiment_file_path(experiment_id: str, file_kind: str) -> Path:
    """Return a registered experiment file for browser download."""

    experiment = get_experiment(experiment_id)
    field_by_kind = {
        "config": ("config_path", "配置文件"),
        "result_table": ("result_table_path", "结果表"),
        "summary": ("summary_path", "实验说明"),
    }
    if file_kind not in field_by_kind:
        raise ValueError("可下载的实验文件类型只有：config、result_table、summary")

    field_name, label = field_by_kind[file_kind]
    raw_path = experiment.get(field_name)
    if not raw_path:
        raise ValueError(f"这个实验没有登记可下载的{label}。")

    file_path = Path(str(raw_path)).expanduser().resolve()
    if not file_path.is_file():
        raise FileNotFoundError(f"{label}不存在，可能被移动或删除：{file_path}")
    return file_path


def _attach_metrics(record: dict[str, Any]) -> dict[str, Any]:
    """Attach metric mapping to an experiment record."""

    with get_connection() as connection:
        rows = connection.execute(
            "SELECT metric_name, metric_value, metric_type FROM experiment_metrics WHERE experiment_id = ?",
            (record["id"],),
        ).fetchall()
    metrics: dict[str, Any] = {}
    for row in rows:
        metrics[str(row["metric_name"])] = _parse_metric_value(row["metric_value"], row["metric_type"])
    record["metrics"] = metrics
    return record


def _find_first_existing(root: Path, names: tuple[str, ...]) -> Path | None:
    """Find the first existing direct child by name."""

    for name in names:
        candidate = root / name
        if candidate.is_file():
            return candidate
    return None


def _resolve_uploaded_experiment_root(upload_dir: Path) -> Path:
    """Find the directory that contains the uploaded experiment package."""

    if (upload_dir / "config.yaml").is_file():
        return upload_dir

    candidates = [
        child
        for child in upload_dir.iterdir()
        if child.is_dir() and (child / "config.yaml").is_file()
    ]
    if len(candidates) == 1:
        return candidates[0]
    if not candidates:
        raise ValueError("上传的实验目录缺少 config.yaml，请选择完整实验目录后再导入。")
    raise ValueError("一次只能导入一个实验目录，请不要同时选择多个实验包。")


def _safe_upload_relative_path(original_filename: str) -> Path:
    """Return a safe relative path from a browser supplied filename."""

    normalized = original_filename.strip().replace("\\", "/")
    if not normalized:
        raise ValueError("上传失败：实验文件名为空，请重新选择实验目录。")

    relative_path = PurePosixPath(normalized)
    if relative_path.is_absolute() or ".." in relative_path.parts:
        raise ValueError(f"上传失败：实验文件名不安全：{original_filename}")

    safe_parts: list[str] = []
    for part in relative_path.parts:
        if part in ("", "."):
            continue
        safe_part = "".join(
            character if character.isalnum() or character in ("-", "_", ".", " ") else "_"
            for character in part
        ).strip()
        if not safe_part:
            raise ValueError(f"上传失败：实验文件名不安全：{original_filename}")
        safe_parts.append(safe_part)

    if not safe_parts:
        raise ValueError("上传失败：实验文件名为空，请重新选择实验目录。")
    return Path(*safe_parts)


def _load_yaml(file_path: Path) -> dict[str, Any]:
    """Load config.yaml as a mapping."""

    try:
        payload = yaml.safe_load(file_path.read_text(encoding="utf-8-sig")) or {}
    except yaml.YAMLError as exc:
        raise ValueError(f"config.yaml 格式不正确：{file_path}") from exc
    except OSError as exc:
        raise ValueError(f"无法读取 config.yaml：{file_path}") from exc
    if not isinstance(payload, dict):
        raise ValueError("config.yaml 顶层必须是键值对象")
    return payload


def _load_metrics(file_path: Path) -> dict[str, Any]:
    """Load metrics.json as a mapping."""

    try:
        payload = json.loads(file_path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"metrics.json 不是合法 JSON：{file_path}") from exc
    except OSError as exc:
        raise ValueError(f"无法读取 metrics.json：{file_path}") from exc
    if not isinstance(payload, dict):
        raise ValueError("metrics.json 顶层必须是键值对象")
    return payload


def _metric_type(value: Any) -> str:
    """Return the persisted metric value type."""

    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, (int, float)):
        return "number"
    return "text"


def _serialize_metric_value(value: Any) -> str:
    """Serialize a metric value for SQLite."""

    if isinstance(value, (dict, list, tuple)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def _parse_metric_value(value: str, metric_type: str) -> Any:
    """Parse a persisted metric value for API output."""

    if metric_type == "number":
        try:
            return float(value)
        except ValueError:
            return value
    if metric_type == "boolean":
        return value.lower() == "true"
    return value
