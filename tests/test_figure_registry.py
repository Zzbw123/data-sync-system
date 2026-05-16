from __future__ import annotations

import json
from pathlib import Path

import yaml

from mcm_dataops.data_registry import register_data
from mcm_dataops.database import fetch_experiment_by_id, list_datasets
from mcm_dataops.experiment_registry import import_experiment
from mcm_dataops.figure_registry import list_figures_for_run, update_figure_metadata
from mcm_dataops.report import build_report_bundle


def test_import_experiment_registers_figures_and_detail_state(tmp_path: Path) -> None:
    project_root = tmp_path
    data_id = _register_dataset(project_root, "train.csv")
    run_dir = _create_run_dir(
        project_root / "incoming_run",
        data_id=data_id,
        experiment_name="baseline_figures",
        model_name="linear_regression",
    )
    (run_dir / "figures" / "curve.svg").write_text("<svg></svg>", encoding="utf-8")
    (run_dir / "figures" / "README.md").write_text("ignore me\n", encoding="utf-8")

    import_output = import_experiment(run_dir, project_root=project_root)
    run_id = _extract_identifier(import_output, "run_id")
    figure_records = list_figures_for_run(run_id, project_root=project_root)
    experiment_record = fetch_experiment_by_id(run_id, project_root=project_root)

    assert "registered_figures: 2" in import_output
    assert len(figure_records) == 2
    assert {figure["figure_type"] for figure in figure_records} == {"png", "svg"}
    assert experiment_record is not None
    assert experiment_record["run_id"] == run_id


def test_report_lists_used_in_paper_figures_with_run_and_data_ids(tmp_path: Path) -> None:
    project_root = tmp_path
    data_id = _register_dataset(project_root, "train.csv")
    run_dir = _create_run_dir(
        project_root / "incoming_run",
        data_id=data_id,
        experiment_name="paper_ready_figures",
        model_name="ridge_regression",
    )

    import_output = import_experiment(run_dir, project_root=project_root)
    run_id = _extract_identifier(import_output, "run_id")
    figure_record = list_figures_for_run(run_id, project_root=project_root)[0]
    update_figure_metadata(
        figure_record["figure_id"],
        caption="Main comparison chart",
        used_in_paper=True,
        project_root=project_root,
    )

    report_output = build_report_bundle(run_id, project_root=project_root)
    report_text = (project_root / "reports" / f"{run_id}_evidence.md").read_text(encoding="utf-8")

    assert "used_in_paper_figure_count: 1" in report_output
    assert "used_in_paper_data_warning: no" in report_output
    assert "## Paper Figures" in report_text
    assert figure_record["figure_id"] in report_text
    assert f"run_id=`{run_id}`" in report_text
    assert f"data_id=`{data_id}`" in report_text
    assert "Main comparison chart" in report_text


def test_report_warns_when_used_in_paper_figures_span_multiple_data_ids(tmp_path: Path) -> None:
    project_root = tmp_path
    data_id_1 = _register_dataset(project_root, "train_a.csv")
    data_id_2 = _register_dataset(
        project_root,
        "train_b.csv",
        content="feature,target\n1,10\n2,22\n3,33\n",
    )

    run_id_1 = _extract_identifier(
        import_experiment(
            _create_run_dir(
                project_root / "incoming_run_a",
                data_id=data_id_1,
                experiment_name="run_a",
                model_name="linear_regression",
            ),
            project_root=project_root,
        ),
        "run_id",
    )
    run_id_2 = _extract_identifier(
        import_experiment(
            _create_run_dir(
                project_root / "incoming_run_b",
                data_id=data_id_2,
                experiment_name="run_b",
                model_name="ridge_regression",
            ),
            project_root=project_root,
        ),
        "run_id",
    )

    for run_id, caption in ((run_id_1, "Figure A"), (run_id_2, "Figure B")):
        figure_record = list_figures_for_run(run_id, project_root=project_root)[0]
        update_figure_metadata(
            figure_record["figure_id"],
            caption=caption,
            used_in_paper=True,
            project_root=project_root,
        )

    report_output = build_report_bundle(
        run_id_1,
        project_root=project_root,
        related_run_ids=[run_id_2],
    )
    report_text = (project_root / "reports" / f"{run_id_1}_evidence.md").read_text(encoding="utf-8")

    assert "used_in_paper_data_warning: yes" in report_output
    assert "Figures marked as `used_in_paper` come from multiple `data_id` values." in report_text
    assert f"`{data_id_1}`" in report_text
    assert f"`{data_id_2}`" in report_text


def _register_dataset(
    project_root: Path,
    file_name: str,
    *,
    content: str = "feature,target\n1,10\n2,20\n3,30\n",
) -> str:
    """Register one dataset and return the generated data_id."""

    data_file = project_root / file_name
    data_file.write_text(content, encoding="utf-8")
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
    experiment_name: str,
    model_name: str,
) -> Path:
    """Create a valid experiment package with one figure file."""

    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "figures").mkdir()
    (run_dir / "figures" / "plot.png").write_bytes(b"fake-image")
    (run_dir / "predictions.csv").write_text(
        "y_true,y_pred,prediction\n10,11,11\n20,21,21\n30,31,31\n",
        encoding="utf-8",
    )
    (run_dir / "notes.md").write_text("# Notes\n\nGenerated for figure tests.\n", encoding="utf-8")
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
    return run_dir


def _extract_identifier(output: str, key: str) -> str:
    """Extract a ``key: value`` line from a plain-text summary."""

    prefix = f"{key}: "
    for line in output.splitlines():
        if line.startswith(prefix):
            return line[len(prefix) :]
    raise AssertionError(f"Key not found in output: {key}")
