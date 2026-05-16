"""Backend-facing wrappers around workspace cleanup helpers."""

from __future__ import annotations

from app.core.config import PROJECT_ROOT
from mcm_dataops.workspace_admin import (
    cleanup_managed_datasets,
    cleanup_managed_runs,
    list_managed_datasets,
    list_managed_runs,
    preview_workspace_cleanup,
    reset_workspace,
)


def list_cleanup_runs() -> list[dict]:
    """Return imported runs that the UI can target for cleanup."""

    return list_managed_runs(PROJECT_ROOT)


def list_cleanup_datasets() -> list[dict]:
    """Return datasets that the UI can target for cleanup."""

    return list_managed_datasets(PROJECT_ROOT)


def cleanup_workspace(
    *,
    scopes: list[str] | None = None,
    run_ids: list[str] | None = None,
    data_ids: list[str] | None = None,
) -> str:
    """Dispatch one cleanup request to the appropriate helper."""

    selection_modes = sum(bool(option) for option in (scopes, run_ids, data_ids))
    if selection_modes > 1:
        raise ValueError("`scopes`, `run_ids`, and `data_ids` cannot be combined.")

    if run_ids:
        return cleanup_managed_runs(run_ids, PROJECT_ROOT)
    if data_ids:
        return cleanup_managed_datasets(data_ids, PROJECT_ROOT)
    return reset_workspace(PROJECT_ROOT, scopes=scopes)


def preview_cleanup_workspace(
    *,
    scopes: list[str] | None = None,
    run_ids: list[str] | None = None,
    data_ids: list[str] | None = None,
) -> dict:
    """Return a structured preview for one cleanup request."""

    return preview_workspace_cleanup(
        PROJECT_ROOT,
        scopes=scopes,
        run_ids=run_ids,
        data_ids=data_ids,
    )
