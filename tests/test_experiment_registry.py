from __future__ import annotations

import json
from pathlib import Path

import yaml

from mcm_dataops.data_registry import register_data
from mcm_dataops.database import update_dataset_status
from mcm_dataops.database import list_datasets
from mcm_dataops.experiment_registry import import_experiment, list_experiments, validate_experiment


def test_validate_and_import_experiment_package(tmp_path: Path) -> None:
    project_root = tmp_path
    data_file = project_root / "train.csv"
    data_file.write_text("feature,target\n1,10\n2,20\n", encoding="utf-8")
    register_data(data_file, target_column="target", project_root=project_root)
    data_id = list_datasets(project_root)[0]["data_id"]

    run_dir = project_root / "incoming_run"
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "figures").mkdir()
    (run_dir / "predictions.csv").write_text(
        "y_true,y_pred,prediction\n10,11,11\n20,19,19\n",
        encoding="utf-8",
    )
    (run_dir / "notes.md").write_text("# Notes\n\nTest experiment package.\n", encoding="utf-8")
    (run_dir / "config.yaml").write_text(
        yaml.safe_dump(
            {
                "data_id": data_id,
                "experiment_name": "baseline_regression",
                "model_name": "linear_regression",
                "target_column": "target",
                "features": ["feature"],
                "params": {"fit_intercept": True},
            },
            allow_unicode=True,
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    (run_dir / "metrics.json").write_text(
        json.dumps({"MAE": 1.2, "RMSE": 1.8, "R2": 0.91}, ensure_ascii=False),
        encoding="utf-8",
    )

    validation_output = validate_experiment(run_dir, project_root=project_root)
    import_output = import_experiment(run_dir, project_root=project_root)
    experiments_output = list_experiments(project_root=project_root)

    experiment_dirs = list((project_root / "experiments").glob("RUN_*"))
    assert "Experiment package validation: PASS" in validation_output
    assert "Experiment imported successfully." in import_output
    assert "failure_analysis:" in import_output
    assert len(experiment_dirs) == 1
    assert (experiment_dirs[0] / "config.yaml").exists()
    assert (experiment_dirs[0] / "failure_analysis.md").exists()
    assert "baseline_regression" in experiments_output
    assert "linear_regression" in experiments_output


def test_deprecated_dataset_adds_validation_and_import_warning(tmp_path: Path) -> None:
    project_root = tmp_path
    data_file = project_root / "train.csv"
    data_file.write_text("feature,target\n1,10\n2,20\n", encoding="utf-8")
    register_data(data_file, target_column="target", project_root=project_root)
    data_id = list_datasets(project_root)[0]["data_id"]
    update_dataset_status(
        data_id,
        "deprecated",
        reason="Superseded by cleaned version.",
        project_root=project_root,
    )

    run_dir = project_root / "deprecated_run"
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "config.yaml").write_text(
        yaml.safe_dump(
            {
                "data_id": data_id,
                "experiment_name": "baseline_regression",
                "model_name": "linear_regression",
            },
            allow_unicode=True,
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    (run_dir / "metrics.json").write_text(
        json.dumps({"MAE": 1.2}, ensure_ascii=False),
        encoding="utf-8",
    )

    validation_output = validate_experiment(run_dir, project_root=project_root)
    import_output = import_experiment(run_dir, project_root=project_root)

    assert "Dataset " + data_id + " is deprecated." in validation_output
    assert "Superseded by cleaned version." in validation_output
    assert "warnings:" in import_output
    assert "deprecated" in import_output


def test_validate_experiment_requires_y_true_and_y_pred_in_predictions(tmp_path: Path) -> None:
    project_root = tmp_path
    data_file = project_root / "train.csv"
    data_file.write_text("feature,target\n1,10\n2,20\n", encoding="utf-8")
    register_data(data_file, target_column="target", project_root=project_root)
    data_id = list_datasets(project_root)[0]["data_id"]

    run_dir = project_root / "invalid_predictions_run"
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "config.yaml").write_text(
        yaml.safe_dump(
            {
                "data_id": data_id,
                "experiment_name": "invalid_predictions",
                "model_name": "linear_regression",
            },
            allow_unicode=True,
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    (run_dir / "metrics.json").write_text(
        json.dumps({"MAE": 1.2}, ensure_ascii=False),
        encoding="utf-8",
    )
    (run_dir / "predictions.csv").write_text("prediction\n11\n19\n", encoding="utf-8")

    validation_output = validate_experiment(run_dir, project_root=project_root)

    assert "Experiment package validation: FAIL" in validation_output
    assert "predictions.csv must contain at least y_true and y_pred" in validation_output
