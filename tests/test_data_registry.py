from __future__ import annotations

from pathlib import Path

import pytest

from mcm_dataops.data_registry import (
    deprecate_data_version,
    diff_data_versions,
    get_recommended_data_version,
    lock_data_version,
    register_data,
)
from mcm_dataops.database import list_datasets


def test_register_data_and_prevent_duplicate(tmp_path: Path) -> None:
    project_root = tmp_path
    csv_path = project_root / "sample.csv"
    csv_path.write_text("x,y\n1,2\n1,\n1,2\n", encoding="utf-8")

    first_output = register_data(csv_path, target_column="y", notes="baseline", project_root=project_root)
    second_output = register_data(csv_path, target_column="y", notes="baseline", project_root=project_root)

    records = list_datasets(project_root)
    assert len(records) == 1
    assert "Dataset registered successfully." in first_output
    assert "duplicate_rows: 1" in first_output
    assert "Dataset already registered. No new record created." in second_output
    assert (project_root / "storage" / "mcm_dataops.db").exists()


def test_diff_data_versions_reports_key_changes(tmp_path: Path) -> None:
    project_root = tmp_path
    first_csv = project_root / "first.csv"
    second_csv = project_root / "second.csv"

    first_csv.write_text("feature,target\n1,10\n2,\n3,30\n", encoding="utf-8")
    second_csv.write_text("feature,target,extra\n1,10,a\n2,20,b\n3,30,c\n4,40,d\n", encoding="utf-8")

    register_data(first_csv, target_column="target", project_root=project_root)
    register_data(second_csv, target_column="target", project_root=project_root)
    records = list_datasets(project_root)

    diff_output = diff_data_versions(records[1]["data_id"], records[0]["data_id"], project_root=project_root)

    assert "Rows: 3 -> 4" in diff_output
    assert "Columns: 2 -> 3" in diff_output
    assert "Added columns: extra" in diff_output
    assert "target: 1 -> 0" in diff_output
    assert "Target column: target vs target (same)" in diff_output
    assert "SHA256: different" in diff_output


def test_lock_and_deprecate_dataset_versions(tmp_path: Path) -> None:
    project_root = tmp_path
    csv_path = project_root / "sample.csv"
    csv_path.write_text("x,y\n1,2\n3,4\n", encoding="utf-8")

    register_data(csv_path, target_column="y", notes="baseline", project_root=project_root)
    data_id = list_datasets(project_root)[0]["data_id"]

    lock_output = lock_data_version(data_id, project_root=project_root)
    recommended = get_recommended_data_version(project_root=project_root)
    deprecate_output = deprecate_data_version(
        data_id,
        reason="Corrected label mapping.",
        project_root=project_root,
    )
    refreshed = list_datasets(project_root)[0]

    assert "Dataset locked successfully." in lock_output
    assert "status: locked" in lock_output
    assert recommended is not None
    assert recommended["data_id"] == data_id
    assert "Dataset deprecated successfully." in deprecate_output
    assert "status: deprecated" in deprecate_output
    assert "status_reason: Corrected label mapping." in deprecate_output
    assert refreshed["status"] == "deprecated"
    assert refreshed["status_reason"] == "Corrected label mapping."


def test_locked_dataset_rejects_silent_metadata_changes(tmp_path: Path) -> None:
    project_root = tmp_path
    csv_path = project_root / "sample.csv"
    csv_path.write_text("x,y\n1,2\n3,4\n", encoding="utf-8")

    register_data(csv_path, target_column="y", notes="baseline", project_root=project_root)
    data_id = list_datasets(project_root)[0]["data_id"]
    lock_data_version(data_id, project_root=project_root)

    with pytest.raises(ValueError) as exc_info:
        register_data(
            csv_path,
            target_column="x",
            notes="new notes",
            project_root=project_root,
        )

    assert "Locked dataset records cannot be modified silently." in str(exc_info.value)
    assert data_id in str(exc_info.value)
