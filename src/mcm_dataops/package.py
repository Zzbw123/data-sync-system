"""Experiment package standard, template generation, and archive export."""

from __future__ import annotations

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from mcm_dataops.database import fetch_experiment_by_id, get_project_root
from mcm_dataops.utils import write_json_file, write_text_file, write_yaml_file

REQUIRED_PACKAGE_FILES = ("config.yaml", "metrics.json")
OPTIONAL_PACKAGE_FILES = ("predictions.csv", "notes.md")
OPTIONAL_PACKAGE_DIRECTORIES = ("figures",)


def describe_standard_package() -> str:
    """Return the standard experiment package layout."""

    lines = [
        "Standard experiment package layout:",
        "RUN_XXX/",
        "  config.yaml",
        "  metrics.json",
        "  predictions.csv",
        "  figures/",
        "  notes.md",
        "",
        "Required config.yaml fields:",
        "- data_id",
        "- experiment_name",
        "- model_name",
        "",
        "Optional config.yaml fields:",
        "- data_file",
        "- target_column",
        "- features",
        "- params",
    ]
    return "\n".join(lines)


def create_experiment_template(
    output_dir: Path,
    data_id: str | None = None,
    experiment_name: str = "example_experiment",
    model_name: str = "baseline_model",
) -> str:
    """Create a standard experiment package template."""

    template_dir = output_dir.expanduser().resolve()
    if template_dir.exists() and any(template_dir.iterdir()):
        raise ValueError(
            f"Template directory already exists and is not empty: {template_dir}"
        )

    template_dir.mkdir(parents=True, exist_ok=True)
    (template_dir / "figures").mkdir(parents=True, exist_ok=True)

    write_yaml_file(
        template_dir / "config.yaml",
        {
            "data_id": data_id or "DATA_YYYYMMDD_001",
            "experiment_name": experiment_name,
            "model_name": model_name,
            "data_file": "data/raw/your_dataset.csv",
            "target_column": "target",
            "features": ["feature_1", "feature_2"],
            "params": {"example_param": 0.1},
        },
    )
    write_json_file(
        template_dir / "metrics.json",
        {"MAE": 0.0, "RMSE": 0.0, "R2": 0.0},
    )
    write_text_file(template_dir / "predictions.csv", "y_true,y_pred\n0,0\n")
    write_text_file(
        template_dir / "notes.md",
        (
            "# Experiment Notes\n\n"
            "- Describe preprocessing decisions.\n"
            "- Record feature selection choices.\n"
            "- Explain why this run matters for the paper.\n"
        ),
    )
    write_text_file(
        template_dir / "figures" / "README.md",
        "Store exported charts for the paper in this directory.\n",
    )

    lines = [
        "Experiment package template created.",
        f"template_dir: {template_dir}",
        "included_files: config.yaml, metrics.json, predictions.csv, notes.md, figures/",
    ]
    return "\n".join(lines)


def export_experiment_package(
    run_id: str,
    output_path: Path | None = None,
    project_root: Path | None = None,
) -> str:
    """Export an imported experiment package as a zip archive."""

    experiment = fetch_experiment_by_id(run_id, project_root)
    if experiment is None:
        raise ValueError(f"Experiment run ID not found: {run_id}")

    run_dir = Path(experiment["config_path"]).resolve().parent
    if not run_dir.is_dir():
        raise ValueError(f"Stored experiment directory does not exist: {run_dir}")

    root_dir = get_project_root(project_root)
    archive_path = (
        output_path.expanduser().resolve()
        if output_path is not None
        else root_dir / "reports" / f"{run_id}_package.zip"
    )
    archive_path.parent.mkdir(parents=True, exist_ok=True)

    with ZipFile(archive_path, mode="w", compression=ZIP_DEFLATED) as archive:
        for directory in sorted(path for path in run_dir.rglob("*") if path.is_dir()):
            relative_dir = Path(run_id) / directory.relative_to(run_dir)
            archive.writestr(f"{relative_dir.as_posix()}/", "")

        for file_path in sorted(path for path in run_dir.rglob("*") if path.is_file()):
            relative_path = Path(run_id) / file_path.relative_to(run_dir)
            archive.write(file_path, arcname=relative_path.as_posix())

    lines = [
        "Experiment package exported successfully.",
        f"run_id: {run_id}",
        f"source_dir: {run_dir}",
        f"archive_path: {archive_path}",
    ]
    return "\n".join(lines)
