from __future__ import annotations

import json
from pathlib import Path

import yaml

from mcm_dataops.compare import compare_runs
from mcm_dataops.data_registry import register_data
from mcm_dataops.database import list_datasets
from mcm_dataops.experiment_registry import import_experiment
from mcm_dataops.package import create_experiment_template, export_experiment_package
from mcm_dataops.report import build_report_bundle


def test_template_export_compare_and_report(tmp_path: Path) -> None:
    project_root = tmp_path

    template_dir = project_root / "template_run"
    template_output = create_experiment_template(
        template_dir,
        data_id="DATA_TEMPLATE_001",
        experiment_name="draft_experiment",
        model_name="ridge_regression",
    )
    assert "Experiment package template created." in template_output
    assert (template_dir / "config.yaml").exists()
    assert (template_dir / "metrics.json").exists()
    assert (template_dir / "figures").is_dir()

    data_file = project_root / "train.csv"
    data_file.write_text("feature,target\n1,10\n2,20\n3,30\n", encoding="utf-8")
    register_data(data_file, target_column="target", project_root=project_root)
    data_id = list_datasets(project_root)[0]["data_id"]

    run_dir_1 = _create_run_dir(
        project_root / "incoming_run_1",
        data_id=data_id,
        experiment_name="baseline_linear",
        model_name="linear_regression",
        metrics={"MAE": 1.2, "RMSE": 1.8, "R2": 0.91},
        predictions="y_true,y_pred,prediction\n10,11,11\n20,21,21\n30,31,31\n",
        params={"alpha": 0.0},
    )
    run_dir_2 = _create_run_dir(
        project_root / "incoming_run_2",
        data_id=data_id,
        experiment_name="baseline_linear_tuned",
        model_name="ridge_regression",
        metrics={"MAE": 1.0, "RMSE": 1.5, "R2": 0.93},
        predictions="y_true,y_pred,prediction\n10,10.5,10.5\n20,20.0,20.0\n30,29.5,29.5\n",
        params={"alpha": 1.0},
    )

    import_output_1 = import_experiment(run_dir_1, project_root=project_root)
    import_output_2 = import_experiment(run_dir_2, project_root=project_root)
    run_id_1 = _extract_identifier(import_output_1, "run_id")
    run_id_2 = _extract_identifier(import_output_2, "run_id")

    compare_output = compare_runs(run_id_1, run_id_2, project_root=project_root)
    export_output = export_experiment_package(run_id_1, project_root=project_root)
    report_output = build_report_bundle(run_id_1, project_root=project_root)

    assert "Metrics diff:" in compare_output
    assert "These experiments cannot be compared fairly directly" not in compare_output
    assert "- MAE: 1.2 -> 1.0" in compare_output
    assert "- experiment_name: baseline_linear -> baseline_linear_tuned" in compare_output
    assert "- y_pred: mean_abs_diff=" in compare_output
    assert "Experiment package exported successfully." in export_output
    assert (project_root / "reports" / f"{run_id_1}_package.zip").exists()
    assert "Evidence-chain report exported successfully." in report_output

    evidence_path = project_root / "reports" / f"{run_id_1}_evidence.md"
    assert evidence_path.exists()
    evidence_text = evidence_path.read_text(encoding="utf-8")
    assert f"# Evidence Chain Summary for {run_id_1}" in evidence_text
    assert f"`{data_id}`" in evidence_text
    assert "Metrics file:" in evidence_text
    assert "## Failure Analysis" in evidence_text


def _create_run_dir(
    run_dir: Path,
    *,
    data_id: str,
    experiment_name: str,
    model_name: str,
    metrics: dict[str, float],
    predictions: str,
    params: dict[str, float],
) -> Path:
    """Create one valid experiment package directory for tests."""

    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "figures").mkdir()
    (run_dir / "figures" / "plot.png").write_bytes(b"fake-image")
    (run_dir / "predictions.csv").write_text(predictions, encoding="utf-8")
    (run_dir / "notes.md").write_text("# Notes\n\nGenerated for tests.\n", encoding="utf-8")
    (run_dir / "config.yaml").write_text(
        yaml.safe_dump(
            {
                "data_id": data_id,
                "experiment_name": experiment_name,
                "model_name": model_name,
                "target_column": "target",
                "features": ["feature"],
                "params": params,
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
