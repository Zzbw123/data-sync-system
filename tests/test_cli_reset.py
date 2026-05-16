from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from typer.testing import CliRunner

from app.core.database import initialize_database as initialize_backend_database
from mcm_dataops.cli import app
from mcm_dataops.database import (
    initialize_database as initialize_cli_database,
    insert_comment,
    insert_dataset,
    insert_experiment,
    insert_figure,
    list_datasets,
    list_experiments,
)

runner = CliRunner()


def test_cli_reset_requires_explicit_confirmation(tmp_path: Path, monkeypatch) -> None:
    project_root = tmp_path
    monkeypatch.chdir(project_root)

    database_path = project_root / "storage" / "mcm_dataops.db"
    database_path.parent.mkdir(parents=True, exist_ok=True)
    database_path.write_text("placeholder", encoding="utf-8")

    result = runner.invoke(app, ["reset"])

    assert result.exit_code == 1
    assert "--yes" in result.stderr
    assert database_path.exists()


def test_cli_reset_removes_managed_data_and_preserves_unmanaged_experiment_paths(
    tmp_path: Path,
    monkeypatch,
) -> None:
    project_root = tmp_path
    monkeypatch.chdir(project_root)

    cli_database_path = project_root / "storage" / "mcm_dataops.db"
    backend_database_path = project_root / "storage" / "mcm_evidence_chain.db"
    uploaded_dataset_path = project_root / "storage" / "uploads" / "datasets" / "20260515" / "train.csv"
    uploaded_experiment_path = (
        project_root / "storage" / "uploads" / "experiments" / "20260515" / "incoming" / "config.yaml"
    )
    imported_run_dir = project_root / "experiments" / "RUN_20260515_001"
    unmanaged_dir = project_root / "experiments" / "manual_notes"
    unmanaged_file = unmanaged_dir / "notes.md"

    cli_database_path.parent.mkdir(parents=True, exist_ok=True)
    cli_database_path.write_text("cli db", encoding="utf-8")
    backend_database_path.write_text("backend db", encoding="utf-8")
    uploaded_dataset_path.parent.mkdir(parents=True, exist_ok=True)
    uploaded_dataset_path.write_text("feature,target\n1,10\n", encoding="utf-8")
    uploaded_experiment_path.parent.mkdir(parents=True, exist_ok=True)
    uploaded_experiment_path.write_text("experiment: upload\n", encoding="utf-8")
    imported_run_dir.mkdir(parents=True, exist_ok=True)
    (imported_run_dir / "config.yaml").write_text("data_id: DATA_001\n", encoding="utf-8")
    unmanaged_dir.mkdir(parents=True, exist_ok=True)
    unmanaged_file.write_text("keep me\n", encoding="utf-8")

    result = runner.invoke(app, ["reset", "--yes"])

    assert result.exit_code == 0
    assert "Workspace reset completed." in result.stdout
    assert not cli_database_path.exists()
    assert not backend_database_path.exists()
    assert not imported_run_dir.exists()
    assert unmanaged_file.exists()
    assert (project_root / "storage" / "uploads" / "datasets").is_dir()
    assert (project_root / "storage" / "uploads" / "experiments").is_dir()
    assert not any((project_root / "storage" / "uploads").rglob("train.csv"))
    assert not any((project_root / "storage" / "uploads").rglob("config.yaml"))
    assert "selected_scopes: databases, uploads, runs" in result.stdout


def test_cli_reset_can_remove_only_uploaded_files(
    tmp_path: Path,
    monkeypatch,
) -> None:
    project_root = tmp_path
    monkeypatch.chdir(project_root)

    cli_database_path = project_root / "storage" / "mcm_dataops.db"
    backend_database_path = project_root / "storage" / "mcm_evidence_chain.db"
    uploaded_dataset_path = project_root / "storage" / "uploads" / "datasets" / "20260515" / "train.csv"
    imported_run_dir = project_root / "experiments" / "RUN_20260515_001"

    cli_database_path.parent.mkdir(parents=True, exist_ok=True)
    cli_database_path.write_text("cli db", encoding="utf-8")
    backend_database_path.write_text("backend db", encoding="utf-8")
    uploaded_dataset_path.parent.mkdir(parents=True, exist_ok=True)
    uploaded_dataset_path.write_text("feature,target\n1,10\n", encoding="utf-8")
    imported_run_dir.mkdir(parents=True, exist_ok=True)
    (imported_run_dir / "config.yaml").write_text("data_id: DATA_001\n", encoding="utf-8")

    result = runner.invoke(app, ["reset", "--yes", "--scope", "uploads"])

    assert result.exit_code == 0
    assert cli_database_path.exists()
    assert backend_database_path.exists()
    assert imported_run_dir.exists()
    assert (project_root / "storage" / "uploads" / "datasets").is_dir()
    assert not any((project_root / "storage" / "uploads").rglob("train.csv"))
    assert "selected_scopes: uploads" in result.stdout


def test_cli_can_list_managed_runs_as_json(tmp_path: Path, monkeypatch) -> None:
    project_root = tmp_path
    monkeypatch.chdir(project_root)

    initialize_cli_database(project_root)
    run_dir = project_root / "experiments" / "RUN_20260515_002"
    run_dir.mkdir(parents=True, exist_ok=True)
    config_path = run_dir / "config.yaml"
    config_path.write_text("data_id: DATA_20260515_001\n", encoding="utf-8")
    insert_experiment(
        {
            "run_id": "RUN_20260515_002",
            "data_id": "DATA_20260515_001",
            "experiment_name": "second experiment",
            "model_name": "xgboost",
            "metrics": "{\"MAE\": 1.2}",
            "config_path": str(config_path.resolve()),
            "predictions_path": None,
            "figures_dir": None,
            "notes_path": None,
            "status": "candidate",
            "imported_at": "2026-05-15T13:00:00",
        },
        project_root,
    )

    result = runner.invoke(app, ["managed-runs", "--json"])

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload[0]["run_id"] == "RUN_20260515_002"
    assert payload[0]["experiment_name"] == "second experiment"
    assert "CLI_DB" in payload[0]["sources_text"]


def test_cli_can_list_managed_datasets_as_json(tmp_path: Path, monkeypatch) -> None:
    project_root = tmp_path
    monkeypatch.chdir(project_root)

    initialize_cli_database(project_root)
    managed_file = project_root / "storage" / "uploads" / "datasets" / "20260515" / "train.csv"
    managed_file.parent.mkdir(parents=True, exist_ok=True)
    managed_file.write_text("feature,target\n1,10\n", encoding="utf-8")
    insert_dataset(
        {
            "data_id": "DATA_20260515_002",
            "file_name": "train.csv",
            "file_path": str(managed_file.resolve()),
            "sha256": "abc123",
            "rows": 1,
            "columns": 2,
            "column_names": "[\"feature\", \"target\"]",
            "missing_summary": "{}",
            "duplicate_rows": 0,
            "target_column": "target",
            "notes": None,
            "status": "draft",
            "status_reason": None,
            "created_at": "2026-05-15T13:00:00",
        },
        project_root,
    )

    result = runner.invoke(app, ["managed-datasets", "--json"])

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload[0]["data_id"] == "DATA_20260515_002"
    assert payload[0]["managed_file"] is True
    assert "CLI_DB" in payload[0]["sources_text"]


def test_cli_reset_can_remove_one_specific_imported_run_everywhere(
    tmp_path: Path,
    monkeypatch,
) -> None:
    project_root = tmp_path
    monkeypatch.chdir(project_root)

    initialize_cli_database(project_root)
    backend_db_path = project_root / "storage" / "mcm_evidence_chain.db"
    initialize_backend_database(backend_db_path)

    run_dir_1 = project_root / "experiments" / "RUN_20260515_001"
    run_dir_2 = project_root / "experiments" / "RUN_20260515_002"
    run_dir_1.mkdir(parents=True, exist_ok=True)
    run_dir_2.mkdir(parents=True, exist_ok=True)
    config_path_1 = run_dir_1 / "config.yaml"
    config_path_2 = run_dir_2 / "config.yaml"
    config_path_1.write_text("data_id: DATA_20260515_001\n", encoding="utf-8")
    config_path_2.write_text("data_id: DATA_20260515_001\n", encoding="utf-8")

    insert_experiment(
        {
            "run_id": "RUN_20260515_001",
            "data_id": "DATA_20260515_001",
            "experiment_name": "first experiment",
            "model_name": "linear",
            "metrics": "{\"MAE\": 2.1}",
            "config_path": str(config_path_1.resolve()),
            "predictions_path": None,
            "figures_dir": None,
            "notes_path": None,
            "status": "candidate",
            "imported_at": "2026-05-15T12:00:00",
        },
        project_root,
    )
    insert_experiment(
        {
            "run_id": "RUN_20260515_002",
            "data_id": "DATA_20260515_001",
            "experiment_name": "second experiment",
            "model_name": "xgboost",
            "metrics": "{\"MAE\": 1.2}",
            "config_path": str(config_path_2.resolve()),
            "predictions_path": None,
            "figures_dir": None,
            "notes_path": None,
            "status": "candidate",
            "imported_at": "2026-05-15T13:00:00",
        },
        project_root,
    )
    insert_figure(
        {
            "figure_id": "FIG_001",
            "run_id": "RUN_20260515_002",
            "data_id": "DATA_20260515_001",
            "file_path": str((run_dir_2 / "figures" / "a.png").resolve()),
            "caption": None,
            "figure_type": "png",
            "used_in_paper": 0,
            "created_at": "2026-05-15T13:10:00",
        },
        project_root,
    )
    insert_comment(
        {
            "comment_id": "COMMENT_001",
            "run_id": "RUN_20260515_002",
            "author": "teammate",
            "content": "remove me",
            "created_at": "2026-05-15T13:15:00",
        },
        project_root,
    )

    with sqlite3.connect(backend_db_path) as connection:
        connection.execute(
            """
            INSERT INTO experiments (
                id, name, experiment_path, dataset_id, config_path,
                result_table_path, figures_dir, summary_path, imported_at, note
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "RUN_20260515_002",
                "second experiment",
                str(run_dir_2.resolve()),
                "DATA_20260515_001",
                str(config_path_2.resolve()),
                None,
                None,
                None,
                "2026-05-15T13:00:00",
                None,
            ),
        )
        connection.execute(
            """
            INSERT INTO experiment_metrics (
                experiment_id, metric_name, metric_value, metric_type
            ) VALUES (?, ?, ?, ?)
            """,
            ("RUN_20260515_002", "MAE", "1.2", "number"),
        )
        connection.commit()

    result = runner.invoke(app, ["reset", "--yes", "--run-id", "RUN_20260515_002"])

    assert result.exit_code == 0
    assert "run_ids: RUN_20260515_002" in result.stdout
    remaining_cli_runs = list_experiments(project_root)
    assert [record["run_id"] for record in remaining_cli_runs] == ["RUN_20260515_001"]
    assert run_dir_1.exists()
    assert not run_dir_2.exists()
    with sqlite3.connect(backend_db_path) as connection:
        backend_experiments = connection.execute("SELECT COUNT(*) FROM experiments").fetchone()[0]
        backend_metrics = connection.execute("SELECT COUNT(*) FROM experiment_metrics").fetchone()[0]
    assert backend_experiments == 0
    assert backend_metrics == 0


def test_cli_reset_can_remove_one_specific_dataset_everywhere_when_unreferenced(
    tmp_path: Path,
    monkeypatch,
) -> None:
    project_root = tmp_path
    monkeypatch.chdir(project_root)

    initialize_cli_database(project_root)
    backend_db_path = project_root / "storage" / "mcm_evidence_chain.db"
    initialize_backend_database(backend_db_path)

    managed_file = project_root / "storage" / "uploads" / "datasets" / "20260515" / "train.csv"
    managed_file.parent.mkdir(parents=True, exist_ok=True)
    managed_file.write_text("feature,target\n1,10\n", encoding="utf-8")

    insert_dataset(
        {
            "data_id": "DATA_20260515_002",
            "file_name": "train.csv",
            "file_path": str(managed_file.resolve()),
            "sha256": "sha-1",
            "rows": 1,
            "columns": 2,
            "column_names": "[\"feature\", \"target\"]",
            "missing_summary": "{}",
            "duplicate_rows": 0,
            "target_column": "target",
            "notes": None,
            "status": "draft",
            "status_reason": None,
            "created_at": "2026-05-15T13:00:00",
        },
        project_root,
    )

    with sqlite3.connect(backend_db_path) as connection:
        connection.execute(
            """
            INSERT INTO datasets (
                id, name, file_path, file_type, file_hash, rows_count,
                columns_count, columns_json, registered_at, note
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "DATA_20260515_002",
                "train.csv",
                str(managed_file.resolve()),
                "csv",
                "sha-1",
                1,
                2,
                "[\"feature\", \"target\"]",
                "2026-05-15T13:00:00",
                None,
            ),
        )
        connection.commit()

    result = runner.invoke(app, ["reset", "--yes", "--data-id", "DATA_20260515_002"])

    assert result.exit_code == 0
    assert "data_ids: DATA_20260515_002" in result.stdout
    assert list_datasets(project_root) == []
    assert not managed_file.exists()
    with sqlite3.connect(backend_db_path) as connection:
        backend_datasets = connection.execute("SELECT COUNT(*) FROM datasets").fetchone()[0]
    assert backend_datasets == 0


def test_cli_reset_blocks_dataset_cleanup_when_runs_still_reference_it(
    tmp_path: Path,
    monkeypatch,
) -> None:
    project_root = tmp_path
    monkeypatch.chdir(project_root)

    initialize_cli_database(project_root)
    managed_file = project_root / "storage" / "uploads" / "datasets" / "20260515" / "train.csv"
    managed_file.parent.mkdir(parents=True, exist_ok=True)
    managed_file.write_text("feature,target\n1,10\n", encoding="utf-8")
    insert_dataset(
        {
            "data_id": "DATA_20260515_003",
            "file_name": "train.csv",
            "file_path": str(managed_file.resolve()),
            "sha256": "sha-2",
            "rows": 1,
            "columns": 2,
            "column_names": "[\"feature\", \"target\"]",
            "missing_summary": "{}",
            "duplicate_rows": 0,
            "target_column": "target",
            "notes": None,
            "status": "draft",
            "status_reason": None,
            "created_at": "2026-05-15T13:00:00",
        },
        project_root,
    )
    run_dir = project_root / "experiments" / "RUN_20260515_003"
    run_dir.mkdir(parents=True, exist_ok=True)
    config_path = run_dir / "config.yaml"
    config_path.write_text("data_id: DATA_20260515_003\n", encoding="utf-8")
    insert_experiment(
        {
            "run_id": "RUN_20260515_003",
            "data_id": "DATA_20260515_003",
            "experiment_name": "referencing experiment",
            "model_name": "linear",
            "metrics": "{\"MAE\": 2.0}",
            "config_path": str(config_path.resolve()),
            "predictions_path": None,
            "figures_dir": None,
            "notes_path": None,
            "status": "candidate",
            "imported_at": "2026-05-15T13:10:00",
        },
        project_root,
    )

    result = runner.invoke(app, ["reset", "--yes", "--data-id", "DATA_20260515_003"])

    assert result.exit_code == 1
    assert "still referenced by experiments" in result.stderr
    assert "RUN_20260515_003" in result.stderr
    assert managed_file.exists()


def test_cli_reset_reports_a_clear_message_when_a_database_file_is_locked(
    tmp_path: Path,
    monkeypatch,
) -> None:
    project_root = tmp_path
    monkeypatch.chdir(project_root)

    database_path = project_root / "storage" / "mcm_dataops.db"
    database_path.parent.mkdir(parents=True, exist_ok=True)
    database_path.write_text("locked", encoding="utf-8")

    original_unlink = Path.unlink

    def fake_unlink(self: Path, *args, **kwargs) -> None:
        if self.resolve() == database_path.resolve():
            raise PermissionError("locked by another process")
        original_unlink(self, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", fake_unlink)

    result = runner.invoke(app, ["reset", "--yes"])

    assert result.exit_code == 1
    assert "another program is still using it" in result.stderr
    assert "Please close the backend, frontend, SQLite viewers" in result.stderr
