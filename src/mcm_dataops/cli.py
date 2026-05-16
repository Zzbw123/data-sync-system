"""Typer-based CLI entrypoint for MCM-DataOps."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import typer

from mcm_dataops.compare import compare_runs
from mcm_dataops.data_registry import (
    deprecate_data_version,
    diff_data_versions,
    list_data,
    lock_data_version,
    register_data,
)
from mcm_dataops.database import initialize_database
from mcm_dataops.experiment_registry import (
    audit_experiment,
    import_experiment,
    list_experiments,
    validate_experiment,
)
from mcm_dataops.package import (
    create_experiment_template,
    describe_standard_package,
    export_experiment_package,
)
from mcm_dataops.report import build_report_bundle
from mcm_dataops.utils import resolve_existing_directory, resolve_existing_file
from mcm_dataops.workspace_admin import (
    cleanup_managed_datasets,
    cleanup_managed_runs,
    render_managed_datasets,
    render_managed_runs,
    reset_workspace,
)

app = typer.Typer(
    help="MCM-DataOps: data consistency and experiment evidence tracking for modeling teams.",
    no_args_is_help=True,
)
data_app = typer.Typer(help="Dataset registration and comparison.", no_args_is_help=True)
experiment_app = typer.Typer(help="Experiment package validation and import.", no_args_is_help=True)
package_app = typer.Typer(help="Experiment package template and export.", no_args_is_help=True)

app.add_typer(data_app, name="data")
app.add_typer(experiment_app, name="experiment")
app.add_typer(package_app, name="package")


def _checked_file(file_path: Path) -> Path:
    """Validate a CLI file argument."""

    return resolve_existing_file(file_path)


def _checked_directory(directory: Path) -> Path:
    """Validate a CLI directory argument."""

    return resolve_existing_directory(directory)


def _echo_or_exit(action: Callable[[], str]) -> None:
    """Run one business action and show a friendly CLI error on failure."""

    try:
        output = action()
    except (FileNotFoundError, NotADirectoryError, IsADirectoryError, ValueError) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    typer.echo(output)


@app.command("init")
def init_workspace() -> None:
    """Create the SQLite database under storage/."""

    db_path = initialize_database()
    typer.echo(f"Workspace initialized.\nDatabase: {db_path}")


@app.command("reset")
def reset_workspace_command(
    yes: bool = typer.Option(
        False,
        "--yes",
        help="Actually delete managed databases, uploads, and imported RUN_* directories.",
    ),
    scope: list[str] | None = typer.Option(
        None,
        "--scope",
        help="Choose one or more cleanup scopes: databases, uploads, runs. Defaults to all scopes.",
    ),
    run_id: list[str] | None = typer.Option(
        None,
        "--run-id",
        help="Delete one or more specific imported RUN IDs from managed databases and run directories.",
    ),
    data_id: list[str] | None = typer.Option(
        None,
        "--data-id",
        help="Delete one or more specific dataset IDs from managed databases and managed upload files.",
    ),
) -> None:
    """Delete managed records and uploaded files for a clean workspace reset."""

    if not yes:
        typer.echo(
            "Error: `mcmops reset` is destructive. Re-run with `--yes` to delete managed "
            "content. Optional `--scope` values: databases, uploads, runs. "
            "Optional `--run-id` values can target specific imported runs. "
            "Optional `--data-id` values can target specific datasets.",
            err=True,
        )
        raise typer.Exit(code=1)

    selection_modes = sum(bool(option) for option in (scope, run_id, data_id))
    if selection_modes > 1:
        typer.echo(
            "Error: `--scope`, `--run-id`, and `--data-id` cannot be combined. "
            "Use one cleanup mode at a time.",
            err=True,
        )
        raise typer.Exit(code=1)

    if run_id:
        _echo_or_exit(lambda: cleanup_managed_runs(run_id))
        return

    if data_id:
        _echo_or_exit(lambda: cleanup_managed_datasets(data_id))
        return

    _echo_or_exit(lambda: reset_workspace(scopes=scope))


@app.command("managed-runs")
def managed_runs_command(
    json_output: bool = typer.Option(
        False,
        "--json",
        help="Output managed imported runs as JSON for scripts.",
    ),
) -> None:
    """List imported runs that can be cleaned up by ID."""

    _echo_or_exit(lambda: render_managed_runs(json_output=json_output))


@app.command("managed-datasets")
def managed_datasets_command(
    json_output: bool = typer.Option(
        False,
        "--json",
        help="Output managed datasets as JSON for scripts.",
    ),
) -> None:
    """List datasets that can be cleaned up by ID."""

    _echo_or_exit(lambda: render_managed_datasets(json_output=json_output))


@data_app.command("register")
def register_data_command(
    file_path: Path = typer.Argument(..., help="Path to the CSV or Excel file."),
    target: str | None = typer.Option(None, "--target", help="Optional target column name."),
    notes: str | None = typer.Option(None, "--notes", help="Optional notes for this dataset."),
) -> None:
    """Register one dataset file."""

    _echo_or_exit(lambda: register_data(_checked_file(file_path), target_column=target, notes=notes))


@data_app.command("list")
def list_data_command() -> None:
    """List registered datasets."""

    _echo_or_exit(list_data)


@data_app.command("diff")
def diff_data_command(
    data_id_1: str = typer.Argument(..., help="The first dataset ID."),
    data_id_2: str = typer.Argument(..., help="The second dataset ID."),
) -> None:
    """Compare two registered datasets."""

    _echo_or_exit(lambda: diff_data_versions(data_id_1, data_id_2))


@data_app.command("lock")
def lock_data_command(
    data_id: str = typer.Argument(..., help="The dataset ID to lock as recommended."),
) -> None:
    """Lock one dataset version."""

    _echo_or_exit(lambda: lock_data_version(data_id))


@data_app.command("deprecate")
def deprecate_data_command(
    data_id: str = typer.Argument(..., help="The dataset ID to deprecate."),
    reason: str = typer.Option(..., "--reason", help="Why this dataset version is deprecated."),
) -> None:
    """Deprecate one dataset version with a reason."""

    _echo_or_exit(lambda: deprecate_data_version(data_id, reason=reason))


@experiment_app.command("validate")
def validate_experiment_command(
    run_dir: Path = typer.Argument(..., help="Path to the experiment package directory."),
) -> None:
    """Validate an experiment package."""

    _echo_or_exit(lambda: validate_experiment(_checked_directory(run_dir)))


@experiment_app.command("import")
def import_experiment_command(
    run_dir: Path = typer.Argument(..., help="Path to the experiment package directory."),
) -> None:
    """Import one experiment package."""

    _echo_or_exit(lambda: import_experiment(_checked_directory(run_dir)))


@experiment_app.command("audit")
def audit_experiment_command(
    run_dir: Path = typer.Argument(..., help="Path to the experiment package directory."),
) -> None:
    """Audit one experiment package and write ``audit_report.md``."""

    _echo_or_exit(lambda: audit_experiment(_checked_directory(run_dir)))


@experiment_app.command("list")
def list_experiments_command() -> None:
    """List imported experiment packages."""

    _echo_or_exit(list_experiments)


@package_app.command("standard")
def package_standard_command() -> None:
    """Show the standard experiment package layout."""

    _echo_or_exit(describe_standard_package)


@package_app.command("template")
def package_template_command(
    output_dir: Path = typer.Argument(..., help="Target directory for the template package."),
    data_id: str | None = typer.Option(None, "--data-id", help="Optional dataset ID placeholder."),
    experiment_name: str = typer.Option(
        "example_experiment",
        "--experiment-name",
        help="Template experiment name.",
    ),
    model_name: str = typer.Option(
        "baseline_model",
        "--model-name",
        help="Template model name.",
    ),
) -> None:
    """Generate a standard experiment package template."""

    _echo_or_exit(
        lambda: create_experiment_template(
            output_dir,
            data_id=data_id,
            experiment_name=experiment_name,
            model_name=model_name,
        )
    )


@package_app.command("export")
def package_export_command(
    run_id: str = typer.Argument(..., help="Imported run ID to export."),
    output: Path | None = typer.Option(
        None,
        "--output",
        help="Optional output zip path. Defaults to reports/<RUN_ID>_package.zip.",
    ),
) -> None:
    """Export an imported experiment package as a zip archive."""

    _echo_or_exit(lambda: export_experiment_package(run_id, output_path=output))


@app.command("compare")
def compare_command(
    run_id_1: str = typer.Argument(..., help="The first experiment run ID."),
    run_id_2: str = typer.Argument(..., help="The second experiment run ID."),
) -> None:
    """Compare two experiment runs."""

    _echo_or_exit(lambda: compare_runs(run_id_1, run_id_2))


@app.command("report")
def report_command(
    run_id: str = typer.Argument(..., help="The experiment run ID to export."),
    output: Path | None = typer.Option(
        None,
        "--output",
        help="Optional output markdown path. Defaults to reports/<RUN_ID>_evidence.md.",
    ),
) -> None:
    """Export evidence-chain report materials."""

    _echo_or_exit(lambda: build_report_bundle(run_id, output_path=output))


def main() -> None:
    """Console-script entrypoint."""

    app()


if __name__ == "__main__":
    main()
