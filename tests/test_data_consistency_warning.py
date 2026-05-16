from __future__ import annotations

import json
from pathlib import Path

import yaml

from mcm_dataops.compare import build_run_comparison, compare_runs
from mcm_dataops.data_registry import register_data
from mcm_dataops.database import fetch_recommended_dataset, list_datasets, update_dataset_status
from mcm_dataops.experiment_registry import import_experiment
from mcm_dataops.report import build_report_bundle


def test_compare_warns_when_runs_use_multiple_data_ids(tmp_path: Path) -> None:
    project_root = tmp_path
    data_id_1 = _register_dataset(project_root, "train_a.csv", "feature,target\n1,10\n2,20\n")
    data_id_2 = _register_dataset(project_root, "train_b.csv", "feature,target\n1,10\n2,21\n3,30\n")

    run_id_1 = _import_run(
        project_root / "run_a",
        project_root=project_root,
        data_id=data_id_1,
        experiment_name="baseline_a",
        model_name="linear_regression",
        metrics={"MAE": 1.1, "RMSE": 1.7},
        predictions="y_true,y_pred,prediction\n10,11,11\n20,19,19\n",
    )
    run_id_2 = _import_run(
        project_root / "run_b",
        project_root=project_root,
        data_id=data_id_2,
        experiment_name="baseline_b",
        model_name="ridge_regression",
        metrics={"MAE": 1.0, "RMSE": 1.5},
        predictions="y_true,y_pred,prediction\n10,10,10\n20,20,20\n30,30,30\n",
    )

    compare_output = compare_runs(run_id_1, run_id_2, project_root=project_root)
    comparison_result = build_run_comparison(run_id_1, run_id_2, project_root=project_root)

    assert "WARNING: Multiple data_id values detected across the selected runs." in compare_output
    assert "这些实验不能直接公平比较" in compare_output
    assert comparison_result.warnings
    assert comparison_result.consistency_check.unique_data_ids == [data_id_1, data_id_2]


def test_report_adds_top_warning_when_multiple_data_ids_are_referenced(tmp_path: Path) -> None:
    project_root = tmp_path
    data_id_1 = _register_dataset(project_root, "train_a.csv", "feature,target\n1,10\n2,20\n")
    data_id_2 = _register_dataset(project_root, "train_b.csv", "feature,target\n1,10\n2,21\n3,30\n")

    run_id_1 = _import_run(
        project_root / "run_a",
        project_root=project_root,
        data_id=data_id_1,
        experiment_name="baseline_a",
        model_name="linear_regression",
        metrics={"MAE": 1.1, "RMSE": 1.7},
        predictions="y_true,y_pred,prediction\n10,11,11\n20,19,19\n",
    )
    run_id_2 = _import_run(
        project_root / "run_b",
        project_root=project_root,
        data_id=data_id_2,
        experiment_name="baseline_b",
        model_name="ridge_regression",
        metrics={"MAE": 1.0, "RMSE": 1.5},
        predictions="y_true,y_pred,prediction\n10,10,10\n20,20,20\n30,30,30\n",
    )

    output = build_report_bundle(
        run_id_1,
        project_root=project_root,
        related_run_ids=[run_id_2],
    )
    report_path = project_root / "reports" / f"{run_id_1}_evidence.md"
    report_text = report_path.read_text(encoding="utf-8")

    assert "Evidence-chain report exported successfully." in output
    assert "data_consistency_warning: yes" in output
    assert report_text.startswith(f"# Evidence Chain Summary for {run_id_1}\n\n> WARNING:")
    assert "Multiple `data_id` values are referenced in this report." in report_text
    assert "这些实验不能直接公平比较" in report_text
    assert f"`{run_id_1}` -> `{data_id_1}`" in report_text
    assert f"`{run_id_2}` -> `{data_id_2}`" in report_text


def test_deprecated_dataset_warning_and_recommended_dataset_are_available(tmp_path: Path) -> None:
    project_root = tmp_path
    locked_data_id = _register_dataset(project_root, "train_locked.csv", "feature,target\n1,10\n2,20\n")
    deprecated_data_id = _register_dataset(
        project_root,
        "train_deprecated.csv",
        "feature,target\n1,10\n2,22\n3,30\n",
    )
    update_dataset_status(locked_data_id, "locked", project_root=project_root)
    update_dataset_status(
        deprecated_data_id,
        "deprecated",
        reason="Replaced by the locked version.",
        project_root=project_root,
    )

    run_id = _import_run(
        project_root / "deprecated_run",
        project_root=project_root,
        data_id=deprecated_data_id,
        experiment_name="deprecated_dataset_run",
        model_name="ridge_regression",
        metrics={"MAE": 1.0},
        predictions="y_true,y_pred,prediction\n10,10,10\n20,20,20\n30,30,30\n",
    )

    compare_output = compare_runs(run_id, run_id, project_root=project_root)
    recommended_dataset = fetch_recommended_dataset(project_root)
    dataset_records = list_datasets(project_root)

    assert "WARNING: Deprecated dataset versions are referenced by the selected runs." in compare_output
    assert deprecated_data_id in compare_output
    assert recommended_dataset is not None
    assert recommended_dataset["data_id"] == locked_data_id
    assert any(record["status"] == "locked" for record in dataset_records)
    assert any(record["status"] == "deprecated" for record in dataset_records)


def _register_dataset(project_root: Path, file_name: str, content: str) -> str:
    """Register one dataset and return its generated data_id."""

    data_file = project_root / file_name
    data_file.write_text(content, encoding="utf-8")
    register_data(data_file, target_column="target", project_root=project_root)
    records = list_datasets(project_root)
    return next(record["data_id"] for record in records if record["file_name"] == file_name)


def _import_run(
    run_dir: Path,
    *,
    project_root: Path,
    data_id: str,
    experiment_name: str,
    model_name: str,
    metrics: dict[str, float],
    predictions: str,
) -> str:
    """Create and import one experiment run, returning the generated run_id."""

    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "figures").mkdir()
    (run_dir / "predictions.csv").write_text(predictions, encoding="utf-8")
    (run_dir / "notes.md").write_text("# Notes\n\nGenerated for warning tests.\n", encoding="utf-8")
    (run_dir / "config.yaml").write_text(
        yaml.safe_dump(
            {
                "data_id": data_id,
                "experiment_name": experiment_name,
                "model_name": model_name,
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
        json.dumps(metrics, ensure_ascii=False),
        encoding="utf-8",
    )

    output = import_experiment(run_dir, project_root=project_root)
    prefix = "run_id: "
    for line in output.splitlines():
        if line.startswith(prefix):
            return line[len(prefix) :]
    raise AssertionError("run_id was not found in import output")
