"""Figure evidence-chain registration and update helpers."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Sequence

from mcm_dataops.database import (
    fetch_figure_by_id,
    generate_sequential_id,
    insert_figure,
    list_figures_by_run_id as fetch_figures_by_run_id,
    list_figures_by_run_ids as fetch_figures_by_run_ids,
    update_figure,
)
from mcm_dataops.utils import current_timestamp

SUPPORTED_FIGURE_EXTENSIONS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".svg",
    ".gif",
    ".bmp",
    ".webp",
    ".pdf",
}


def register_figures_for_run(
    run_id: str,
    data_id: str,
    figures_dir: Path | None,
    project_root: Path | None = None,
) -> list[dict[str, Any]]:
    """Scan a run's figures directory and register supported figure files."""

    if figures_dir is None or not figures_dir.is_dir():
        return []

    records: list[dict[str, Any]] = []
    for file_path in sorted(path for path in figures_dir.rglob("*") if path.is_file()):
        if file_path.suffix.lower() not in SUPPORTED_FIGURE_EXTENSIONS:
            continue

        record = {
            "figure_id": generate_sequential_id("FIG", "figures", "figure_id", project_root),
            "run_id": run_id,
            "data_id": data_id,
            "file_path": str(file_path.resolve()),
            "caption": None,
            "figure_type": _infer_figure_type(file_path),
            "used_in_paper": 0,
            "created_at": current_timestamp(),
        }
        insert_figure(record, project_root)
        records.append(_normalize_figure_record(record))

    return records


def list_figures_for_run(
    run_id: str,
    project_root: Path | None = None,
) -> list[dict[str, Any]]:
    """Return all figures for one run with normalized booleans."""

    return [_normalize_figure_record(record) for record in fetch_figures_by_run_id(run_id, project_root)]


def list_figures_for_runs(
    run_ids: Sequence[str],
    project_root: Path | None = None,
) -> list[dict[str, Any]]:
    """Return figures for many runs with normalized booleans."""

    return [
        _normalize_figure_record(record)
        for record in fetch_figures_by_run_ids(list(run_ids), project_root)
    ]


def update_figure_metadata(
    figure_id: str,
    *,
    caption: str | None = None,
    used_in_paper: bool | None = None,
    project_root: Path | None = None,
) -> dict[str, Any]:
    """Update a figure caption and paper-usage flag."""

    existing = fetch_figure_by_id(figure_id, project_root)
    if existing is None:
        raise ValueError(f"Figure ID not found: {figure_id}")

    normalized_caption = existing.get("caption")
    if caption is not None:
        stripped_caption = caption.strip()
        normalized_caption = stripped_caption or None

    normalized_used = int(existing.get("used_in_paper") or 0)
    if used_in_paper is not None:
        normalized_used = 1 if used_in_paper else 0

    refreshed = update_figure(
        figure_id,
        caption=normalized_caption,
        used_in_paper=normalized_used,
        project_root=project_root,
    )
    return _normalize_figure_record(refreshed)


def build_used_in_paper_summary(
    run_ids: Sequence[str],
    project_root: Path | None = None,
) -> dict[str, Any]:
    """Build a summary for used-in-paper figures across one or more runs."""

    figures = [
        figure
        for figure in list_figures_for_runs(run_ids, project_root)
        if figure["used_in_paper"]
    ]
    unique_data_ids = list(dict.fromkeys(str(figure["data_id"]) for figure in figures))
    return {
        "figures": figures,
        "unique_data_ids": unique_data_ids,
        "has_multiple_data_ids": len(unique_data_ids) > 1,
    }


def _infer_figure_type(file_path: Path) -> str:
    """Infer a compact figure type from the file extension."""

    return file_path.suffix.lower().lstrip(".") or "unknown"


def _normalize_figure_record(record: dict[str, Any]) -> dict[str, Any]:
    """Normalize stored figure records for application use."""

    normalized = dict(record)
    normalized["used_in_paper"] = bool(normalized.get("used_in_paper"))
    return normalized
