from __future__ import annotations

from pathlib import Path

from app.services import workspace_admin_service
from mcm_dataops.database import initialize_database as initialize_cli_database
from mcm_dataops.database import insert_dataset, insert_experiment


def test_preview_lists_selected_scope_targets(tmp_path: Path, monkeypatch) -> None:
    project_root = tmp_path
    monkeypatch.setattr(workspace_admin_service, "PROJECT_ROOT", project_root)

    cli_db_path = project_root / "storage" / "mcm_dataops.db"
    backend_db_path = project_root / "storage" / "mcm_evidence_chain.db"
    cli_db_path.parent.mkdir(parents=True, exist_ok=True)
    cli_db_path.write_text("cli db", encoding="utf-8")
    backend_db_path.write_text("backend db", encoding="utf-8")
    run_dir = project_root / "experiments" / "RUN_20260515_001"
    run_dir.mkdir(parents=True, exist_ok=True)

    payload = workspace_admin_service.preview_cleanup_workspace(scopes=["databases", "runs"])

    titles = {item["title"] for item in payload["items"]}
    assert payload["mode"] == "scopes"
    assert "mcm_dataops.db" in titles
    assert "mcm_evidence_chain.db" in titles
    assert "RUN_20260515_001" in titles


def test_preview_reports_dataset_reference_blockers(tmp_path: Path, monkeypatch) -> None:
    project_root = tmp_path
    monkeypatch.setattr(workspace_admin_service, "PROJECT_ROOT", project_root)

    initialize_cli_database(project_root)
    managed_file = project_root / "storage" / "uploads" / "datasets" / "20260515" / "train.csv"
    managed_file.parent.mkdir(parents=True, exist_ok=True)
    managed_file.write_text("feature,target\n1,10\n", encoding="utf-8")

    insert_dataset(
        {
            "data_id": "DATA_20260515_010",
            "file_name": "train.csv",
            "file_path": str(managed_file.resolve()),
            "sha256": "sha-preview-1",
            "rows": 1,
            "columns": 2,
            "column_names": "[\"feature\", \"target\"]",
            "missing_summary": "{}",
            "duplicate_rows": 0,
            "target_column": "target",
            "notes": None,
            "status": "draft",
            "status_reason": None,
            "created_at": "2026-05-15T14:30:00",
        },
        project_root,
    )

    run_dir = project_root / "experiments" / "RUN_20260515_010"
    run_dir.mkdir(parents=True, exist_ok=True)
    config_path = run_dir / "config.yaml"
    config_path.write_text("data_id: DATA_20260515_010\n", encoding="utf-8")
    insert_experiment(
        {
            "run_id": "RUN_20260515_010",
            "data_id": "DATA_20260515_010",
            "experiment_name": "preview blocker",
            "model_name": "linear",
            "metrics": "{\"MAE\": 1.0}",
            "config_path": str(config_path.resolve()),
            "predictions_path": None,
            "figures_dir": None,
            "notes_path": None,
            "status": "candidate",
            "imported_at": "2026-05-15T14:31:00",
        },
        project_root,
    )

    payload = workspace_admin_service.preview_cleanup_workspace(data_ids=["DATA_20260515_010"])

    assert payload["mode"] == "datasets"
    assert payload["blocking_messages"]
    assert "RUN_20260515_010" in payload["blocking_messages"][0]
