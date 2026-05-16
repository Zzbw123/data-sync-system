from __future__ import annotations

import json
from pathlib import Path

import yaml
from typer.testing import CliRunner

from mcm_dataops.cli import app
from mcm_dataops.data_registry import register_data
from mcm_dataops.database import list_datasets
from mcm_dataops.experiment_registry import audit_experiment, import_experiment

runner = CliRunner()


def test_audit_command_writes_report_and_surfaces_soft_risks(
    tmp_path: Path,
    monkeypatch,
) -> None:
    project_root = tmp_path
    monkeypatch.chdir(project_root)
    data_id = _register_dataset(project_root, "train.csv", row_count=200)
    run_dir = _create_run_dir(
        project_root / "audit_run",
        data_id=data_id,
        metrics={"MAE": 0.2, "R2": 0.995},
        predictions_rows=5,
        with_figure=False,
        notes_text="",
    )

    result = runner.invoke(app, ["experiment", "audit", str(run_dir)])

    assert result.exit_code == 0
    assert "Experiment package audit: WARN" in result.stdout
    assert "audit_report:" in result.stdout

    report_path = run_dir / "audit_report.md"
    assert report_path.exists()
    report_text = report_path.read_text(encoding="utf-8")
    assert "missing common metrics: RMSE" in report_text
    assert "does not contain any supported figure file" in report_text
    assert "notes.md is empty" in report_text
    assert "does not prove leakage" in report_text
    assert "please check the split strategy" in report_text


def test_import_experiment_generates_audit_report_in_imported_run(tmp_path: Path) -> None:
    project_root = tmp_path
    data_id = _register_dataset(project_root, "train.csv", row_count=20)
    run_dir = _create_run_dir(
        project_root / "import_run",
        data_id=data_id,
        metrics={"MAE": 0.8, "RMSE": 1.1, "R2": 0.92},
        predictions_rows=20,
        with_figure=True,
        notes_text="# Notes\n\nImport test.\n",
    )

    import_output = import_experiment(run_dir, project_root=project_root)

    assert "audit_status: PASS" in import_output
    run_id = _extract_identifier(import_output, "run_id")
    imported_report = project_root / "experiments" / run_id / "audit_report.md"
    assert imported_report.exists()
    assert "overall_status: `PASS`" in imported_report.read_text(encoding="utf-8")


def test_audit_function_matches_cli_report_output(tmp_path: Path) -> None:
    project_root = tmp_path
    data_id = _register_dataset(project_root, "train.csv", row_count=15)
    run_dir = _create_run_dir(
        project_root / "direct_audit_run",
        data_id=data_id,
        metrics={"MAE": 1.0, "RMSE": 1.5, "R2": 0.85},
        predictions_rows=15,
        with_figure=True,
        notes_text="# Notes\n\nDirect audit.\n",
    )

    output = audit_experiment(run_dir, project_root=project_root)

    assert "Experiment package audit: PASS" in output
    assert "Checklist:" in output
    assert (run_dir / "audit_report.md").exists()


def _register_dataset(project_root: Path, file_name: str, row_count: int) -> str:
    """Register one dataset and return the generated data_id."""

    data_file = project_root / file_name
    rows = ["feature,target"] + [f"{index},{index * 10}" for index in range(1, row_count + 1)]
    data_file.write_text("\n".join(rows) + "\n", encoding="utf-8")
    register_data(data_file, target_column="target", project_root=project_root)
    return next(
        record["data_id"]
        for record in list_datasets(project_root)
        if record["file_name"] == file_name
    )


def _create_run_dir(
    run_dir: Path,
    *,
    data_id: str,
    metrics: dict[str, float],
    predictions_rows: int,
    with_figure: bool,
    notes_text: str,
) -> Path:
    """Create one experiment package directory for audit tests."""

    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "figures").mkdir()
    if with_figure:
        (run_dir / "figures" / "plot.png").write_bytes(b"fake-image")

    prediction_lines = ["y_true,y_pred"]
    prediction_lines.extend(f"{index},{index + 0.5}" for index in range(1, predictions_rows + 1))
    (run_dir / "predictions.csv").write_text("\n".join(prediction_lines) + "\n", encoding="utf-8")
    (run_dir / "notes.md").write_text(notes_text, encoding="utf-8")
    (run_dir / "config.yaml").write_text(
        yaml.safe_dump(
            {
                "data_id": data_id,
                "experiment_name": "audit_candidate",
                "model_name": "ridge_regression",
            },
            allow_unicode=True,
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    (run_dir / "metrics.json").write_text(
        json.dumps(metrics, ensure_ascii=False),
        encoding="utf-8",
    )
    return run_dir


def _extract_identifier(output: str, key: str) -> str:
    """Extract a ``key: value`` line from a plain-text summary."""

    prefix = f"{key}: "
    for line in output.splitlines():
        if line.startswith(prefix):
            return line[len(prefix) :]
    raise AssertionError(f"Key not found in output: {key}")
