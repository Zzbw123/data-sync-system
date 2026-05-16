from __future__ import annotations

import json
from pathlib import Path

import yaml

from mcm_dataops.data_registry import register_data
from mcm_dataops.database import list_datasets
from mcm_dataops.experiment_registry import import_experiment
from mcm_dataops.failure_analysis import generate_failure_analysis
from mcm_dataops.report import build_report_bundle


def test_import_generates_failure_analysis_markdown_and_top_samples(tmp_path: Path) -> None:
    project_root = tmp_path
    data_id = _register_dataset(project_root, "train.csv")
    run_id = _import_run(
        project_root / "incoming_run",
        project_root=project_root,
        data_id=data_id,
        predictions=(
            "sample_id,y_true,y_pred,prediction\n"
            "A,10,11,11\n"
            "B,20,27,27\n"
            "C,30,29,29\n"
        ),
    )

    analysis = generate_failure_analysis(run_id, project_root=project_root)

    assert analysis is not None
    assert analysis.markdown_path.exists()
    assert analysis.top_error_samples[0]["sample_id"] == "B"
    assert analysis.top_error_samples[0]["abs_error"] == 7.0
    markdown_text = analysis.markdown_path.read_text(encoding="utf-8")
    assert "# Failure Analysis for " + run_id in markdown_text
    assert "Top 20 Samples By Abs Error" in markdown_text


def test_failure_analysis_builds_time_bucket_summary_and_samples(tmp_path: Path) -> None:
    project_root = tmp_path
    data_id = _register_dataset(project_root, "train.csv")
    run_id = _import_run(
        project_root / "timed_run",
        project_root=project_root,
        data_id=data_id,
        predictions=(
            "timestamp,y_true,y_pred,prediction\n"
            "2026-05-14 09:00:00,10,12,12\n"
            "2026-05-14 09:30:00,20,21,21\n"
            "2026-05-14 10:00:00,30,35,35\n"
        ),
    )

    analysis = generate_failure_analysis(run_id, project_root=project_root)

    assert analysis is not None
    assert analysis.time_column == "timestamp"
    assert len(analysis.time_bucket_summary) == 2
    assert len(analysis.top_error_samples) == 3
    assert analysis.top_error_samples[0]["abs_error"] == 5.0


def test_report_can_include_failure_analysis_section(tmp_path: Path) -> None:
    project_root = tmp_path
    data_id = _register_dataset(project_root, "train.csv")
    run_id = _import_run(
        project_root / "report_run",
        project_root=project_root,
        data_id=data_id,
        predictions=(
            "y_true,y_pred,prediction\n"
            "10,12,12\n"
            "20,25,25\n"
            "30,29,29\n"
        ),
    )

    output = build_report_bundle(run_id, project_root=project_root)
    report_text = (project_root / "reports" / f"{run_id}_evidence.md").read_text(encoding="utf-8")

    assert "failure_analysis_generated: yes" in output
    assert "## Failure Analysis" in report_text
    assert "Top Failure Samples" in report_text
    assert "abs_error=`5.0`" in report_text


def _register_dataset(project_root: Path, file_name: str) -> str:
    """Register one dataset and return the generated data_id."""

    data_file = project_root / file_name
    data_file.write_text("feature,target\n1,10\n2,20\n3,30\n", encoding="utf-8")
    register_data(data_file, target_column="target", project_root=project_root)
    return next(
        record["data_id"]
        for record in list_datasets(project_root)
        if record["file_name"] == file_name
    )


def _import_run(
    run_dir: Path,
    *,
    project_root: Path,
    data_id: str,
    predictions: str,
) -> str:
    """Create and import one experiment run for failure-analysis tests."""

    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "figures").mkdir()
    (run_dir / "figures" / "plot.png").write_bytes(b"fake-image")
    (run_dir / "predictions.csv").write_text(predictions, encoding="utf-8")
    (run_dir / "notes.md").write_text("# Notes\n\nGenerated for failure analysis tests.\n", encoding="utf-8")
    (run_dir / "config.yaml").write_text(
        yaml.safe_dump(
            {
                "data_id": data_id,
                "experiment_name": "failure_analysis_run",
                "model_name": "linear_regression",
                "target_column": "target",
                "features": ["feature"],
                "params": {"alpha": 0.1},
            },
            allow_unicode=True,
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    (run_dir / "metrics.json").write_text(
        json.dumps({"MAE": 1.0, "RMSE": 1.5}, ensure_ascii=False),
        encoding="utf-8",
    )

    output = import_experiment(run_dir, project_root=project_root)
    prefix = "run_id: "
    for line in output.splitlines():
        if line.startswith(prefix):
            return line[len(prefix) :]
    raise AssertionError("run_id was not found in import output")
