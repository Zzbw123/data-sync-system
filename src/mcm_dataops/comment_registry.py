"""Team-comment helpers for experiment detail pages."""

from __future__ import annotations

from typing import Any

from mcm_dataops.database import (
    fetch_experiment_by_id,
    generate_sequential_id,
    insert_comment,
    list_comments_by_run_id as fetch_comments_by_run_id,
)
from mcm_dataops.utils import current_timestamp


def add_comment(
    run_id: str,
    author: str,
    content: str,
    project_root=None,
) -> dict[str, Any]:
    """Add one teammate comment to an experiment run."""

    normalized_author = author.strip()
    normalized_content = content.strip()
    if not normalized_author:
        raise ValueError("Comment author cannot be empty.")
    if not normalized_content:
        raise ValueError("Comment content cannot be empty.")

    if fetch_experiment_by_id(run_id, project_root) is None:
        raise ValueError(f"Experiment run ID not found: {run_id}")

    record = {
        "comment_id": generate_sequential_id("COMMENT", "comments", "comment_id", project_root),
        "run_id": run_id,
        "author": normalized_author,
        "content": normalized_content,
        "created_at": current_timestamp(),
    }
    insert_comment(record, project_root)
    return record


def list_comments_for_run(
    run_id: str,
    project_root=None,
) -> list[dict[str, Any]]:
    """List teammate comments for one run."""

    return fetch_comments_by_run_id(run_id, project_root)
