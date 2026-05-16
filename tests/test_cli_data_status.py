from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from mcm_dataops.cli import app
from mcm_dataops.database import list_datasets

runner = CliRunner()


def test_cli_can_lock_and_deprecate_dataset_versions(tmp_path: Path, monkeypatch) -> None:
    project_root = tmp_path
    monkeypatch.chdir(project_root)

    data_file = project_root / "train.csv"
    data_file.write_text("feature,target\n1,10\n2,20\n", encoding="utf-8")

    register_result = runner.invoke(
        app,
        ["data", "register", str(data_file), "--target", "target", "--notes", "cli test"],
    )
    assert register_result.exit_code == 0

    data_id = list_datasets(project_root)[0]["data_id"]

    lock_result = runner.invoke(app, ["data", "lock", data_id])
    deprecate_result = runner.invoke(
        app,
        ["data", "deprecate", data_id, "--reason", "Superseded by a corrected dataset."],
    )

    assert lock_result.exit_code == 0
    assert "Dataset locked successfully." in lock_result.stdout
    assert "status: locked" in lock_result.stdout
    assert deprecate_result.exit_code == 0
    assert "Dataset deprecated successfully." in deprecate_result.stdout
    assert "status: deprecated" in deprecate_result.stdout
    assert "status_reason: Superseded by a corrected dataset." in deprecate_result.stdout
