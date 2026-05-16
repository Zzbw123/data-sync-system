from __future__ import annotations

import json
from pathlib import Path

import yaml

from mcm_dataops.comment_registry import add_comment, list_comments_for_run
from mcm_dataops.data_registry import register_data
from mcm_dataops.database import (
    list_datasets,
    list_experiments,
    fetch_experiment_by_id,
    update_experiment_status,
)
from mcm_dataops.experiment_registry import import_experiment
from mcm_dataops.report import build_report_bundle


def test_imported_experiment_defaults_to_candidate_status(tmp_path: Path) -> None:
    project_root = tmp_path
    data_id = _register_dataset(project_root, "train.csv")
    run_id = _import_run(
        project_root / "incoming_run",
        project_root=project_root,
        data_id=data_id,
        experiment_name="baseline_candidate",
        model_name="linear_regression",
    )

    records = list_experiments(project_root=project_root)

    assert records[0]["run_id"] == run_id
    assert records[0]["status"] == "candidate"


def test_detail_state_contains_comments_and_status_filter_works(tmp_path: Path) -> None:
    project_root = tmp_path
    data_id = _register_dataset(project_root, "train.csv")
    accepted_run_id = _import_run(
        project_root / "accepted_run",
        project_root=project_root,
        data_id=data_id,
        experiment_name="accepted_run",
        model_name="linear_regression",
    )
    rejected_run_id = _import_run(
        project_root / "rejected_run",
        project_root=project_root,
        data_id=data_id,
        experiment_name="rejected_run",
        model_name="ridge_regression",
    )

    update_experiment_status(accepted_run_id, "accepted", project_root=project_root)
    update_experiment_status(rejected_run_id, "rejected", project_root=project_root)
    comment = add_comment(
        accepted_run_id,
        author="Alice",
        content="This run is stable enough for the draft.",
        project_root=project_root,
    )

    experiment_record = fetch_experiment_by_id(accepted_run_id, project_root=project_root)
    comment_records = list_comments_for_run(accepted_run_id, project_root=project_root)
    filtered_records = list_experiments(project_root=project_root, statuses=["accepted"])

    assert experiment_record is not None
    assert experiment_record["status"] == "accepted"
    assert len(comment_records) == 1
    assert comment_records[0]["comment_id"] == comment["comment_id"]
    assert [record["run_id"] for record in filtered_records] == [accepted_run_id]


def test_report_defaults_to_candidate_and_accepted_and_keeps_failure_cases_separate(tmp_path: Path) -> None:
    project_root = tmp_path
    data_id = _register_dataset(project_root, "train.csv")
    main_run_id = _import_run(
        project_root / "main_run",
        project_root=project_root,
        data_id=data_id,
        experiment_name="main_run",
        model_name="linear_regression",
    )
    accepted_run_id = _import_run(
        project_root / "accepted_run",
        project_root=project_root,
        data_id=data_id,
        experiment_name="accepted_run",
        model_name="ridge_regression",
    )
    failure_run_id = _import_run(
        project_root / "failure_run",
        project_root=project_root,
        data_id=data_id,
        experiment_name="failure_run",
        model_name="xgboost",
    )
    rejected_run_id = _import_run(
        project_root / "rejected_run",
        project_root=project_root,
        data_id=data_id,
        experiment_name="rejected_run",
        model_name="svm",
    )

    update_experiment_status(main_run_id, "accepted", project_root=project_root)
    update_experiment_status(accepted_run_id, "accepted", project_root=project_root)
    update_experiment_status(failure_run_id, "failure_case", project_root=project_root)
    update_experiment_status(rejected_run_id, "rejected", project_root=project_root)
    add_comment(
        failure_run_id,
        author="Bob",
        content="Diverged after feature scaling.",
        project_root=project_root,
    )

    output = build_report_bundle(
        main_run_id,
        project_root=project_root,
        related_run_ids=[accepted_run_id, failure_run_id, rejected_run_id],
    )
    report_text = (project_root / "reports" / f"{main_run_id}_evidence.md").read_text(encoding="utf-8")

    assert "default_export_statuses: accepted, candidate" in output
    assert "excluded_experiment_count: 1" in output
    assert "failure_case_count: 1" in output
    assert "## Comparison Context" in report_text
    assert f"`{main_run_id}` uses `{data_id}`" in report_text
    assert f"`{accepted_run_id}` uses `{data_id}`" in report_text
    assert "NOTE: Some related experiments were skipped by the default export status rule." in report_text
    assert rejected_run_id in report_text
    assert "## Failure Case Analysis" in report_text
    assert failure_run_id in report_text
    assert "Diverged after feature scaling." in report_text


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
    experiment_name: str,
    model_name: str,
) -> str:
    """Create and import one experiment run."""

    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "figures").mkdir()
    (run_dir / "figures" / "plot.png").write_bytes(b"fake-image")
    (run_dir / "predictions.csv").write_text(
        "y_true,y_pred,prediction\n10,11,11\n20,21,21\n30,31,31\n",
        encoding="utf-8",
    )
    (run_dir / "notes.md").write_text("# Notes\n\nGenerated for status tests.\n", encoding="utf-8")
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
        json.dumps({"MAE": 1.0, "RMSE": 1.5}, ensure_ascii=False),
        encoding="utf-8",
    )

    output = import_experiment(run_dir, project_root=project_root)
    prefix = "run_id: "
    for line in output.splitlines():
        if line.startswith(prefix):
            return line[len(prefix) :]
    raise AssertionError("run_id was not found in import output")
