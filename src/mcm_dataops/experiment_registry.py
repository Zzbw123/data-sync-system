"""Experiment package validation and import logic."""

from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from mcm_dataops.database import (
    fetch_dataset_by_id,
    generate_sequential_id,
    insert_experiment,
    list_experiments as fetch_experiments,
)
from mcm_dataops.failure_analysis import generate_failure_analysis
from mcm_dataops.figure_registry import register_figures_for_run
from mcm_dataops.utils import (
    current_timestamp,
    format_table,
    json_dumps,
    json_loads,
    load_tabular_data,
    load_json_file,
    load_yaml_file,
    summarize_mapping,
    truncate_text,
    write_text_file,
)


@dataclass
class ExperimentValidationResult:
    """Structured validation result for an experiment package."""

    run_dir: Path
    config_path: Path
    metrics_path: Path
    predictions_path: Path
    figures_dir: Path
    notes_path: Path
    config: dict[str, Any] = field(default_factory=dict)
    metrics: dict[str, Any] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def is_valid(self) -> bool:
        """Return whether the package passed validation."""

        return not self.errors


@dataclass
class ExperimentAuditCheck:
    """One audit checklist item and its outcome."""

    title: str
    status: str
    detail: str


@dataclass
class ExperimentAuditResult:
    """Structured experiment-package audit result."""

    run_dir: Path
    report_path: Path
    validation_result: ExperimentValidationResult
    checks: list[ExperimentAuditCheck] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    dataset_row_count: int | None = None
    predictions_row_count: int | None = None
    generated_at: str = field(default_factory=current_timestamp)

    @property
    def overall_status(self) -> str:
        """Return PASS/WARN/FAIL based on the collected findings."""

        if self.errors:
            return "FAIL"
        if self.warnings:
            return "WARN"
        return "PASS"


def validate_experiment(run_dir: Path, project_root: Path | None = None) -> str:
    """Validate one experiment package and return a readable report."""

    result = validate_experiment_package(run_dir, project_root)
    return format_validation_result(result)


def validate_experiment_package(
    run_dir: Path,
    project_root: Path | None = None,
) -> ExperimentValidationResult:
    """Validate one experiment package and return structured details."""

    package_dir = run_dir.resolve()
    result = ExperimentValidationResult(
        run_dir=package_dir,
        config_path=package_dir / "config.yaml",
        metrics_path=package_dir / "metrics.json",
        predictions_path=package_dir / "predictions.csv",
        figures_dir=package_dir / "figures",
        notes_path=package_dir / "notes.md",
    )

    if not result.config_path.is_file():
        result.errors.append("Missing required file: config.yaml")
    else:
        try:
            config_payload = load_yaml_file(result.config_path)
        except ValueError as exc:
            result.errors.append(str(exc))
        else:
            if not isinstance(config_payload, dict):
                result.errors.append("config.yaml must contain a mapping/object at the top level.")
            else:
                result.config = config_payload
                _validate_config_payload(result, project_root)

    if not result.metrics_path.is_file():
        result.errors.append("Missing required file: metrics.json")
    else:
        try:
            metrics_payload = load_json_file(result.metrics_path)
        except ValueError as exc:
            result.errors.append(str(exc))
        else:
            if not isinstance(metrics_payload, dict):
                result.errors.append("metrics.json must contain a JSON object.")
            else:
                result.metrics = metrics_payload

    if result.figures_dir.exists() and not result.figures_dir.is_dir():
        result.errors.append("figures exists but is not a directory.")
    elif not result.figures_dir.exists():
        result.warnings.append("Optional directory missing: figures/")

    if result.predictions_path.exists() and not result.predictions_path.is_file():
        result.errors.append("predictions.csv exists but is not a file.")
    elif not result.predictions_path.exists():
        result.warnings.append("Optional file missing: predictions.csv")
    else:
        try:
            predictions_frame = load_tabular_data(result.predictions_path)
        except ValueError as exc:
            result.errors.append(str(exc))
        else:
            _validate_predictions_payload(predictions_frame, result.predictions_path, result)

    if result.notes_path.exists() and not result.notes_path.is_file():
        result.errors.append("notes.md exists but is not a file.")
    elif not result.notes_path.exists():
        result.warnings.append("Optional file missing: notes.md")

    return result


def import_experiment(run_dir: Path, project_root: Path | None = None) -> str:
    """Validate, copy, and register one experiment package."""

    result = validate_experiment_package(run_dir, project_root)
    if not result.is_valid:
        raise ValueError(
            "Experiment package validation failed. Import stopped.\n"
            + format_validation_result(result)
        )

    run_id = generate_sequential_id("RUN", "experiments", "run_id", project_root)
    destination_dir = (Path(project_root) if project_root else Path.cwd()).resolve() / "experiments" / run_id
    destination_dir.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(result.run_dir, destination_dir)
    audit_result = audit_experiment_package(
        destination_dir,
        project_root=project_root,
        output_path=destination_dir / "audit_report.md",
    )

    record = {
        "run_id": run_id,
        "data_id": result.config["data_id"],
        "experiment_name": result.config["experiment_name"],
        "model_name": result.config["model_name"],
        "metrics": json_dumps(result.metrics),
        "config_path": str((destination_dir / "config.yaml").resolve()),
        "predictions_path": _optional_resolved_path(destination_dir / "predictions.csv"),
        "figures_dir": _optional_resolved_path(destination_dir / "figures"),
        "notes_path": _optional_resolved_path(destination_dir / "notes.md"),
        "status": "candidate",
        "imported_at": current_timestamp(),
    }
    insert_experiment(record, project_root)
    figure_records = register_figures_for_run(
        run_id,
        record["data_id"],
        destination_dir / "figures",
        project_root,
    )
    failure_analysis_result = generate_failure_analysis(run_id, project_root)

    lines = [
        "Experiment imported successfully.",
        f"run_id: {run_id}",
        f"data_id: {record['data_id']}",
        f"experiment_name: {record['experiment_name']}",
        f"model_name: {record['model_name']}",
        f"status: {record['status']}",
        f"metrics: {summarize_mapping(result.metrics)}",
        f"registered_figures: {len(figure_records)}",
        f"audit_status: {audit_result.overall_status}",
        f"audit_report: {audit_result.report_path}",
        (
            "failure_analysis: "
            f"{failure_analysis_result.markdown_path if failure_analysis_result is not None else 'not generated'}"
        ),
        f"stored_at: {destination_dir.resolve()}",
    ]
    combined_warnings = list(dict.fromkeys([*result.warnings, *audit_result.warnings]))
    if combined_warnings:
        lines.append("warnings: " + "; ".join(combined_warnings))
    return "\n".join(lines)


def list_experiments(project_root: Path | None = None) -> str:
    """Return a plain-text experiment table."""

    records = fetch_experiments(project_root)
    if not records:
        return "No experiments imported yet."

    rows = []
    for record in records:
        metrics = json_loads(record.get("metrics"), default={}) or {}
        rows.append(
            {
                "run_id": record["run_id"],
                "data_id": record["data_id"],
                "experiment_name": truncate_text(record["experiment_name"], max_length=24),
                "model_name": truncate_text(record["model_name"], max_length=18),
                "status": record.get("status", "candidate"),
                "metrics": truncate_text(
                    summarize_mapping(metrics),
                    max_length=40,
                ),
                "imported_at": record["imported_at"],
            }
        )

    table = format_table(
        rows,
        [
            ("run_id", "run_id"),
            ("data_id", "data_id"),
            ("experiment_name", "experiment_name"),
            ("model_name", "model_name"),
            ("status", "status"),
            ("metrics", "metrics"),
            ("imported_at", "imported_at"),
        ],
    )
    return f"Imported experiments:\n{table}"


def audit_experiment(
    run_dir: Path,
    project_root: Path | None = None,
    output_path: Path | None = None,
) -> str:
    """Audit one experiment package, write ``audit_report.md``, and return a summary."""

    result = audit_experiment_package(run_dir, project_root=project_root, output_path=output_path)
    return format_audit_result(result)


def audit_experiment_package(
    run_dir: Path,
    project_root: Path | None = None,
    output_path: Path | None = None,
) -> ExperimentAuditResult:
    """Audit one experiment package and persist the markdown audit report."""

    validation_result = validate_experiment_package(run_dir, project_root)
    report_path = (
        output_path.expanduser().resolve()
        if output_path is not None
        else run_dir.resolve() / "audit_report.md"
    )
    audit_result = ExperimentAuditResult(
        run_dir=run_dir.resolve(),
        report_path=report_path,
        validation_result=validation_result,
    )

    _collect_audit_checks(audit_result, project_root)
    write_text_file(report_path, render_audit_report_markdown(audit_result))
    return audit_result


def format_validation_result(result: ExperimentValidationResult) -> str:
    """Render a validation result into a readable report."""

    status = "PASS" if result.is_valid else "FAIL"
    lines = [
        f"Experiment package validation: {status}",
        f"run_dir: {result.run_dir}",
        f"config.yaml: {'found' if result.config_path.is_file() else 'missing'}",
        f"metrics.json: {'found' if result.metrics_path.is_file() else 'missing'}",
        (
            "data_id: "
            f"{result.config.get('data_id', '<missing>') if result.config else '<unavailable>'}"
        ),
    ]

    if result.errors:
        lines.append("Errors:")
        lines.extend(f"- {error}" for error in result.errors)

    if result.warnings:
        lines.append("Warnings:")
        lines.extend(f"- {warning}" for warning in result.warnings)

    if result.is_valid:
        lines.append(
            "Summary: "
            f"experiment_name={result.config.get('experiment_name')}, "
            f"model_name={result.config.get('model_name')}, "
            f"metrics={summarize_mapping(result.metrics)}"
        )

    return "\n".join(lines)


def format_audit_result(result: ExperimentAuditResult) -> str:
    """Render an audit result into a readable CLI summary."""

    lines = [
        f"Experiment package audit: {result.overall_status}",
        f"run_dir: {result.run_dir}",
        f"audit_report: {result.report_path}",
        f"generated_at: {result.generated_at}",
    ]

    if result.errors:
        lines.append("Errors:")
        lines.extend(f"- {error}" for error in result.errors)

    if result.warnings:
        lines.append("Warnings:")
        lines.extend(f"- {warning}" for warning in result.warnings)

    lines.append("Checklist:")
    lines.extend(f"- [{check.status}] {check.title}: {check.detail}" for check in result.checks)
    return "\n".join(lines)


def render_audit_report_markdown(result: ExperimentAuditResult) -> str:
    """Render the persisted markdown audit report."""

    lines = [
        "# Experiment Audit Report",
        "",
        f"- overall_status: `{result.overall_status}`",
        f"- generated_at: `{result.generated_at}`",
        f"- run_dir: `{result.run_dir}`",
        "",
        "## Checklist",
        "",
    ]
    lines.extend(
        f"- [{check.status}] **{check.title}**: {check.detail}"
        for check in result.checks
    )

    if result.errors:
        lines.extend(["", "## Errors", ""])
        lines.extend(f"- {error}" for error in result.errors)

    if result.warnings:
        lines.extend(["", "## Warnings", ""])
        lines.extend(f"- {warning}" for warning in result.warnings)

    lines.extend(
        [
            "",
            "## Validation Snapshot",
            "",
            f"- validation_status: `{'PASS' if result.validation_result.is_valid else 'FAIL'}`",
            (
                "- data_id: "
                f"`{result.validation_result.config.get('data_id', '<missing>') if result.validation_result.config else '<unavailable>'}`"
            ),
            f"- metrics: `{summarize_mapping(result.validation_result.metrics)}`",
            (
                "- predictions_rows: "
                f"`{result.predictions_row_count if result.predictions_row_count is not None else 'unavailable'}`"
            ),
            (
                "- dataset_rows: "
                f"`{result.dataset_row_count if result.dataset_row_count is not None else 'unavailable'}`"
            ),
        ]
    )
    return "\n".join(lines) + "\n"


def _validate_config_payload(
    result: ExperimentValidationResult,
    project_root: Path | None,
) -> None:
    """Validate required config fields and dataset linkage."""

    required_fields = ["data_id", "experiment_name", "model_name"]
    for field_name in required_fields:
        value = result.config.get(field_name)
        if value in (None, ""):
            result.errors.append(f"config.yaml is missing required field: {field_name}")

    data_id = result.config.get("data_id")
    if data_id in (None, ""):
        return

    dataset = fetch_dataset_by_id(str(data_id), project_root)
    if dataset is None:
        result.errors.append(f"Dataset ID referenced by config.yaml is not registered: {data_id}")
        return

    if dataset.get("status") == "deprecated":
        reason = dataset.get("status_reason") or "No reason provided."
        result.warnings.append(
            f"Dataset {data_id} is deprecated. Review before importing this experiment. reason: {reason}"
        )


def _optional_resolved_path(path: Path) -> str | None:
    """Return the resolved path string if the target exists."""

    if not path.exists():
        return None
    return str(path.resolve())


def _validate_predictions_payload(
    predictions_frame,
    predictions_path: Path,
    result: ExperimentValidationResult,
) -> None:
    """Validate the minimum prediction schema needed for failure analysis."""

    required_columns = {"y_true", "y_pred"}
    missing_columns = required_columns.difference(predictions_frame.columns)
    if missing_columns:
        missing_text = ", ".join(sorted(missing_columns))
        result.errors.append(
            "predictions.csv must contain at least y_true and y_pred for failure analysis. "
            f"Missing columns: {missing_text}. file: {predictions_path}"
        )


def _collect_audit_checks(
    audit_result: ExperimentAuditResult,
    project_root: Path | None,
) -> None:
    """Populate audit checklist findings from validation results and file contents."""

    validation = audit_result.validation_result
    config = validation.config
    metrics = validation.metrics
    data_id = str(config.get("data_id") or "").strip()

    if data_id:
        dataset = fetch_dataset_by_id(data_id, project_root)
        if dataset is None:
            detail = f"config.yaml references unregistered data_id `{data_id}`."
            _append_audit_check(audit_result, "Config data_id registration", "FAIL", detail)
            audit_result.errors.append(detail)
        else:
            audit_result.dataset_row_count = int(dataset["rows"])
            _append_audit_check(
                audit_result,
                "Config data_id registration",
                "PASS",
                f"config.yaml references registered data_id `{data_id}`.",
            )
    else:
        detail = "config.yaml does not provide a usable `data_id`."
        _append_audit_check(audit_result, "Config data_id registration", "FAIL", detail)
        audit_result.errors.append(detail)

    metric_keys = {"MAE", "RMSE", "R2"}
    missing_metrics = sorted(metric_keys.difference(metrics))
    if missing_metrics:
        missing_text = ", ".join(missing_metrics)
        detail = f"metrics.json is missing common metrics: {missing_text}."
        _append_audit_check(audit_result, "Common metrics coverage", "WARN", detail)
        audit_result.warnings.append(detail)
    else:
        _append_audit_check(
            audit_result,
            "Common metrics coverage",
            "PASS",
            "metrics.json includes MAE, RMSE, and R2.",
        )

    if validation.predictions_path.is_file():
        try:
            predictions_frame = load_tabular_data(validation.predictions_path)
        except ValueError as exc:
            detail = f"predictions.csv could not be read for audit: {exc}"
            _append_audit_check(audit_result, "Prediction schema", "FAIL", detail)
            audit_result.errors.append(detail)
        else:
            audit_result.predictions_row_count = len(predictions_frame.index)
            missing_columns = sorted({"y_true", "y_pred"}.difference(predictions_frame.columns))
            if missing_columns:
                missing_text = ", ".join(missing_columns)
                detail = f"predictions.csv is missing required columns: {missing_text}."
                _append_audit_check(audit_result, "Prediction schema", "FAIL", detail)
                audit_result.errors.append(detail)
            else:
                _append_audit_check(
                    audit_result,
                    "Prediction schema",
                    "PASS",
                    "predictions.csv includes y_true and y_pred.",
                )
    else:
        detail = "predictions.csv is missing, so downstream error analysis cannot run."
        _append_audit_check(audit_result, "Prediction schema", "WARN", detail)
        audit_result.warnings.append(detail)

    figure_count = _count_supported_figure_files(validation.figures_dir)
    if figure_count > 0:
        _append_audit_check(
            audit_result,
            "Figure evidence",
            "PASS",
            f"figures/ contains {figure_count} supported figure file(s).",
        )
    else:
        detail = "figures/ does not contain any supported figure file. Add at least one exported chart."
        _append_audit_check(audit_result, "Figure evidence", "WARN", detail)
        audit_result.warnings.append(detail)

    if validation.notes_path.is_file():
        notes_text = validation.notes_path.read_text(encoding="utf-8").strip()
        if notes_text:
            _append_audit_check(
                audit_result,
                "Notes completeness",
                "PASS",
                "notes.md contains non-empty teammate notes.",
            )
        else:
            detail = "notes.md is empty. Add experiment context for teammates and paper drafting."
            _append_audit_check(audit_result, "Notes completeness", "WARN", detail)
            audit_result.warnings.append(detail)
    else:
        detail = "notes.md is missing. Add a short experiment summary for the evidence chain."
        _append_audit_check(audit_result, "Notes completeness", "WARN", detail)
        audit_result.warnings.append(detail)

    _check_high_r2_risk(audit_result)
    _check_prediction_row_mismatch(audit_result)


def _append_audit_check(
    audit_result: ExperimentAuditResult,
    title: str,
    status: str,
    detail: str,
) -> None:
    """Append one audit check in a consistent shape."""

    audit_result.checks.append(ExperimentAuditCheck(title=title, status=status, detail=detail))


def _count_supported_figure_files(figures_dir: Path) -> int:
    """Count supported figure files under ``figures/``."""

    if not figures_dir.is_dir():
        return 0
    return sum(
        1
        for file_path in figures_dir.rglob("*")
        if file_path.is_file() and file_path.suffix.lower() in {".png", ".jpg", ".jpeg", ".svg", ".gif", ".bmp", ".webp", ".pdf"}
    )


def _check_high_r2_risk(audit_result: ExperimentAuditResult) -> None:
    """Add a soft warning when the reported R2 is unusually high."""

    raw_r2 = audit_result.validation_result.metrics.get("R2")
    try:
        r2_value = float(raw_r2)
    except (TypeError, ValueError):
        _append_audit_check(
            audit_result,
            "High R2 leakage hint",
            "PASS",
            "R2 is unavailable or non-numeric, so no leakage hint was triggered.",
        )
        return

    if r2_value > 0.99:
        detail = (
            f"R2={r2_value:.4f} is unusually high. This does not prove leakage, "
            "but the team should double-check feature construction and split boundaries."
        )
        _append_audit_check(audit_result, "High R2 leakage hint", "WARN", detail)
        audit_result.warnings.append(detail)
        return

    _append_audit_check(
        audit_result,
        "High R2 leakage hint",
        "PASS",
        f"R2={r2_value:.4f} did not cross the soft leakage warning threshold.",
    )


def _check_prediction_row_mismatch(audit_result: ExperimentAuditResult) -> None:
    """Add a soft warning when prediction rows look very far from dataset rows."""

    if audit_result.dataset_row_count is None or audit_result.predictions_row_count is None:
        _append_audit_check(
            audit_result,
            "Prediction row count sanity check",
            "PASS",
            "Dataset rows or prediction rows are unavailable, so no split-size warning was evaluated.",
        )
        return

    dataset_rows = audit_result.dataset_row_count
    prediction_rows = audit_result.predictions_row_count
    if dataset_rows <= 0:
        _append_audit_check(
            audit_result,
            "Prediction row count sanity check",
            "PASS",
            "Registered dataset row count is not positive, so no split-size warning was evaluated.",
        )
        return

    ratio = prediction_rows / dataset_rows
    if prediction_rows > dataset_rows or ratio < 0.10:
        detail = (
            f"predictions.csv has {prediction_rows} row(s) while dataset `{audit_result.validation_result.config.get('data_id')}` "
            f"has {dataset_rows}. This may be valid for a split dataset, but please check the split strategy."
        )
        _append_audit_check(audit_result, "Prediction row count sanity check", "WARN", detail)
        audit_result.warnings.append(detail)
        return

    _append_audit_check(
        audit_result,
        "Prediction row count sanity check",
        "PASS",
        f"predictions.csv row count ({prediction_rows}) looks plausible relative to dataset rows ({dataset_rows}).",
    )
