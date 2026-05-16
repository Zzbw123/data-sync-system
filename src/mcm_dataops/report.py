"""Evidence-chain report export for paper materials."""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

from mcm_dataops.comment_registry import list_comments_for_run
from mcm_dataops.compare import (
    DataConsistencyCheck,
    build_data_consistency_check,
    build_dataset_status_markdown_warning_lines,
)
from mcm_dataops.database import fetch_dataset_by_id, fetch_experiment_by_id, get_project_root
from mcm_dataops.failure_analysis import FailureAnalysisResult, generate_failure_analysis
from mcm_dataops.figure_registry import build_used_in_paper_summary, list_figures_for_run
from mcm_dataops.utils import json_loads, load_yaml_file, write_text_file

DEFAULT_REPORT_EXPERIMENT_STATUSES = {"accepted", "candidate"}


def build_report_bundle(
    run_id: str,
    output_path: Path | None = None,
    project_root: Path | None = None,
    related_run_ids: Sequence[str] | None = None,
) -> str:
    """Build a markdown evidence summary for one imported experiment run."""

    experiment = fetch_experiment_by_id(run_id, project_root)
    if experiment is None:
        raise ValueError(f"Experiment run ID not found: {run_id}")

    dataset = fetch_dataset_by_id(experiment["data_id"], project_root)
    if dataset is None:
        raise ValueError(
            f"Dataset linked to the experiment is missing from the registry: {experiment['data_id']}"
        )

    config_path = Path(experiment["config_path"]).resolve()
    config = load_yaml_file(config_path)
    if not isinstance(config, dict):
        raise ValueError(f"config.yaml must contain an object: {config_path}")

    root_dir = get_project_root(project_root)
    report_path = (
        output_path.expanduser().resolve()
        if output_path is not None
        else root_dir / "reports" / f"{run_id}_evidence.md"
    )
    report_path.parent.mkdir(parents=True, exist_ok=True)

    metrics = json_loads(experiment["metrics"], default={}) or {}
    figures_dir = _resolve_optional_path(experiment.get("figures_dir"))
    predictions_path = _resolve_optional_path(experiment.get("predictions_path"))
    notes_path = _resolve_optional_path(experiment.get("notes_path"))
    run_figures = list_figures_for_run(run_id, project_root)
    run_comments = list_comments_for_run(run_id, project_root)
    run_failure_analysis = generate_failure_analysis(run_id, project_root)

    referenced_run_ids = [run_id]
    if related_run_ids:
        referenced_run_ids.extend(str(related_run_id) for related_run_id in related_run_ids)

    report_context = _build_report_context(referenced_run_ids, project_root)
    consistency_check = build_data_consistency_check(report_context["comparison_experiments"])
    warning_lines = consistency_check.to_markdown_warning_lines()
    dataset_status_warning_lines = build_dataset_status_markdown_warning_lines(
        report_context["comparison_experiments"],
        project_root,
    )
    used_figure_summary = build_used_in_paper_summary(report_context["included_run_ids"], project_root)
    used_figure_warning_lines = _build_used_figure_warning_lines(used_figure_summary)

    comparison_context_lines = _build_comparison_context_lines(consistency_check)
    failure_analysis_lines = _build_failure_analysis_lines(run_failure_analysis)
    failure_case_lines = _build_failure_case_lines(report_context["failure_case_experiments"], project_root)
    excluded_status_lines = _build_excluded_status_lines(report_context["excluded_experiments"])

    content = "\n".join(
        [
            f"# Evidence Chain Summary for {run_id}",
            "",
            *warning_lines,
            *dataset_status_warning_lines,
            *used_figure_warning_lines,
            *excluded_status_lines,
            "## Run Overview",
            f"- Run ID: `{run_id}`",
            f"- Imported at: `{experiment['imported_at']}`",
            f"- Experiment name: `{experiment['experiment_name']}`",
            f"- Model name: `{experiment['model_name']}`",
            f"- Data ID: `{experiment['data_id']}`",
            f"- Experiment status: `{experiment.get('status', 'candidate')}`",
            "",
            *comparison_context_lines,
            "## Data Source",
            f"- Registered dataset file: `{dataset['file_path']}`",
            f"- File name: `{dataset['file_name']}`",
            f"- SHA256: `{dataset['sha256']}`",
            f"- Shape: `{dataset['rows']} rows x {dataset['columns']} columns`",
            f"- Target column: `{dataset.get('target_column') or '-'}`",
            f"- Dataset notes: `{dataset.get('notes') or '-'}`",
            f"- Dataset status: `{dataset.get('status') or 'draft'}`",
            f"- Dataset status reason: `{dataset.get('status_reason') or '-'}`",
            f"- Dataset registered at: `{dataset['created_at']}`",
            "",
            "## Config Source",
            f"- Config file: `{config_path}`",
            f"- Config experiment_name: `{config.get('experiment_name', '-')}`",
            f"- Config model_name: `{config.get('model_name', '-')}`",
            f"- Config target_column: `{config.get('target_column', '-')}`",
            f"- Config features: `{_render_config_value(config.get('features'))}`",
            f"- Config params: `{_render_config_value(config.get('params'))}`",
            "",
            "## Metrics Source",
            f"- Metrics file: `{config_path.parent / 'metrics.json'}`",
            *[f"- {metric}: `{value}`" for metric, value in metrics.items()],
            "",
            "## Predictions Source",
            f"- Predictions file: `{predictions_path or '-'}`",
            "",
            "## Figure Source",
            f"- Figures directory: `{figures_dir or '-'}`",
            *[
                (
                    f"- Figure `{figure['figure_id']}`: file=`{figure['file_path']}`, "
                    f"type=`{figure['figure_type']}`, caption=`{figure.get('caption') or '-'}`, "
                    f"used_in_paper=`{figure['used_in_paper']}`"
                )
                for figure in run_figures
            ],
            "",
            "## Paper Figures",
            *(_build_used_figure_lines(used_figure_summary) or ["- No figures are marked as used in the paper."]),
            "",
            "## Notes Source",
            f"- Notes file: `{notes_path or '-'}`",
            "",
            "## Team Comments",
            *(
                [
                    f"- `{comment['created_at']}` | `{comment['author']}`: {comment['content']}"
                    for comment in run_comments
                ]
                or ["- No teammate comments recorded for this run."]
            ),
            "",
            *failure_analysis_lines,
            *failure_case_lines,
            "## Paper Evidence Checklist",
            f"- Metrics in the paper should cite run `{run_id}` and metrics file `{config_path.parent / 'metrics.json'}`.",
            f"- Data statements should cite data version `{dataset['data_id']}` and sha256 `{dataset['sha256']}`.",
            f"- Figures should be traced back to the registered figure records under run `{run_id}`.",
            f"- Prediction-based tables should be traced back to `{predictions_path or '-'}`.",
            f"- Narrative experiment notes should be traced back to `{notes_path or '-'}`.",
        ]
    )
    write_text_file(report_path, content + "\n")

    lines = [
        "Evidence-chain report exported successfully.",
        f"run_id: {run_id}",
        f"report_path: {report_path}",
        f"dataset_id: {dataset['data_id']}",
        f"referenced_data_ids: {', '.join(consistency_check.unique_data_ids)}",
        f"data_consistency_warning: {'yes' if not consistency_check.is_consistent else 'no'}",
        f"default_export_statuses: {', '.join(sorted(DEFAULT_REPORT_EXPERIMENT_STATUSES))}",
        f"excluded_experiment_count: {len(report_context['excluded_experiments'])}",
        f"failure_case_count: {len(report_context['failure_case_experiments'])}",
        f"failure_analysis_generated: {'yes' if run_failure_analysis is not None else 'no'}",
        f"figure_count: {len(run_figures)}",
        f"used_in_paper_figure_count: {len(used_figure_summary['figures'])}",
        (
            "used_in_paper_data_warning: "
            f"{'yes' if used_figure_summary['has_multiple_data_ids'] else 'no'}"
        ),
    ]
    return "\n".join(lines)


def _resolve_optional_path(path_value: str | None) -> Path | None:
    """Resolve an optional path string if present."""

    if not path_value:
        return None
    return Path(path_value).resolve()


def _render_config_value(value: object) -> str:
    """Render config list/dict values for markdown output."""

    if value in (None, ""):
        return "-"
    if isinstance(value, (list, dict, tuple)):
        return str(value)
    return str(value)


def _build_comparison_context_lines(
    consistency_check: DataConsistencyCheck,
) -> list[str]:
    """Build an optional comparison-context section for the report."""

    run_to_data_id = consistency_check.run_to_data_id
    if len(run_to_data_id) <= 1:
        return []

    lines = ["## Comparison Context"]
    lines.extend(f"- `{run_id}` uses `{data_id}`" for run_id, data_id in run_to_data_id.items())
    lines.append("")
    return lines


def _build_used_figure_lines(summary: dict[str, object]) -> list[str]:
    """Build report lines for figures marked as used in the paper."""

    figures = summary["figures"]
    if not isinstance(figures, list):
        return []

    lines: list[str] = []
    for figure in figures:
        lines.append(
            (
                f"- `{figure['figure_id']}` | run_id=`{figure['run_id']}` | "
                f"data_id=`{figure['data_id']}` | type=`{figure['figure_type']}` | "
                f"caption=`{figure.get('caption') or '-'}` | path=`{figure['file_path']}`"
            )
        )
    return lines


def _build_used_figure_warning_lines(summary: dict[str, object]) -> list[str]:
    """Warn when paper figures come from multiple dataset versions."""

    if not bool(summary.get("has_multiple_data_ids")):
        return []

    unique_data_ids = summary.get("unique_data_ids") or []
    unique_text = ", ".join(f"`{data_id}`" for data_id in unique_data_ids)
    return [
        "> WARNING: Figures marked as `used_in_paper` come from multiple `data_id` values.",
        f"> used_in_paper data_id values: {unique_text}",
        "> Paper figures should be checked carefully before direct side-by-side use.",
        "",
    ]


def _build_report_context(
    referenced_run_ids: Sequence[str],
    project_root: Path | None = None,
) -> dict[str, object]:
    """Split requested runs into main comparison, failure-case, and excluded groups."""

    experiments = []
    for run_id in referenced_run_ids:
        experiment = fetch_experiment_by_id(str(run_id), project_root)
        if experiment is None:
            raise ValueError(f"Experiment run ID not found: {run_id}")
        experiments.append(experiment)

    primary_experiment = experiments[0]
    comparison_experiments = [primary_experiment]
    failure_case_experiments: list[dict[str, object]] = []
    excluded_experiments: list[dict[str, object]] = []

    for experiment in experiments[1:]:
        status = str(experiment.get("status", "candidate"))
        if status in DEFAULT_REPORT_EXPERIMENT_STATUSES:
            comparison_experiments.append(experiment)
            continue
        if status == "failure_case":
            failure_case_experiments.append(experiment)
            continue
        excluded_experiments.append(experiment)

    included_run_ids = [str(experiment["run_id"]) for experiment in comparison_experiments]
    included_run_ids.extend(str(experiment["run_id"]) for experiment in failure_case_experiments)

    return {
        "comparison_experiments": comparison_experiments,
        "failure_case_experiments": failure_case_experiments,
        "excluded_experiments": excluded_experiments,
        "included_run_ids": included_run_ids,
    }


def _build_failure_case_lines(
    failure_case_experiments: list[dict[str, object]],
    project_root: Path | None = None,
) -> list[str]:
    """Build the failure-case analysis section for the report."""

    if not failure_case_experiments:
        return []

    lines = ["## Failure Case Analysis"]
    for experiment in failure_case_experiments:
        comments = list_comments_for_run(str(experiment["run_id"]), project_root)
        failure_analysis = generate_failure_analysis(str(experiment["run_id"]), project_root)
        comment_summary = (
            "; ".join(f"{comment['author']}: {comment['content']}" for comment in comments)
            if comments
            else "No teammate comments."
        )
        lines.append(
            (
                f"- `{experiment['run_id']}` | data_id=`{experiment['data_id']}` | "
                f"status=`{experiment.get('status', 'failure_case')}` | "
                f"experiment_name=`{experiment['experiment_name']}` | "
                f"model_name=`{experiment['model_name']}` | comments={comment_summary}"
            )
        )
        if failure_analysis is not None:
            lines.extend(
                [
                    f"  failure_analysis_file: `{failure_analysis.markdown_path}`",
                    f"  analyzed_rows: `{failure_analysis.analyzed_row_count}`",
                    f"  excluded_rows: `{failure_analysis.excluded_row_count}`",
                    "  top_abs_error_samples:",
                ]
            )
            lines.extend(
                [
                    (
                        f"  - sample_index=`{sample['sample_index']}` | y_true=`{sample.get('y_true')}` | "
                        f"y_pred=`{sample.get('y_pred')}` | error=`{sample.get('error')}` | "
                        f"abs_error=`{sample.get('abs_error')}` | relative_error=`{sample.get('relative_error')}`"
                    )
                    for sample in failure_analysis.top_error_samples[:5]
                ]
                or ["  - No analyzable samples."]
            )
    lines.append("")
    return lines


def _build_excluded_status_lines(excluded_experiments: list[dict[str, object]]) -> list[str]:
    """Build a note for experiments skipped by the default export status rule."""

    if not excluded_experiments:
        return []

    details = ", ".join(
        f"`{experiment['run_id']}`({experiment.get('status', 'unknown')})"
        for experiment in excluded_experiments
    )
    return [
        "> NOTE: Some related experiments were skipped by the default export status rule.",
        f"> skipped runs: {details}",
        "",
    ]


def _build_failure_analysis_lines(
    analysis: FailureAnalysisResult | None,
) -> list[str]:
    """Build the main run failure-analysis section for the report."""

    if analysis is None:
        return ["## Failure Analysis", "- No predictions.csv available for failure analysis.", ""]

    lines = [
        "## Failure Analysis",
        f"- Analysis file: `{analysis.markdown_path}`",
        f"- Predictions file: `{analysis.predictions_path}`",
        f"- Rows analyzed: `{analysis.analyzed_row_count}` / `{analysis.sample_count}`",
        f"- Excluded rows: `{analysis.excluded_row_count}`",
        f"- Rows with y_true = 0: `{analysis.zero_true_row_count}`",
        f"- Time column: `{analysis.time_column or '-'}`",
        "",
        "### Top Failure Samples",
    ]
    lines.extend(
        [
            (
                f"- sample_index=`{sample['sample_index']}` | y_true=`{sample.get('y_true')}` | "
                f"y_pred=`{sample.get('y_pred')}` | error=`{sample.get('error')}` | "
                f"abs_error=`{sample.get('abs_error')}` | relative_error=`{sample.get('relative_error')}`"
            )
            for sample in analysis.top_error_samples
        ]
        or ["- No analyzable samples."]
    )

    lines.extend(["", "### Error By Time Bucket"])
    lines.extend(
        [
            (
                f"- time_bucket=`{bucket['time_bucket']}` | sample_count=`{bucket['sample_count']}` | "
                f"mean_abs_error=`{bucket['mean_abs_error']}` | max_abs_error=`{bucket['max_abs_error']}` | "
                f"mean_relative_error=`{bucket.get('mean_relative_error')}`"
            )
            for bucket in analysis.time_bucket_summary
        ]
        or ["- No time or timestamp column available for time-bucket analysis."]
    )
    lines.append("")
    return lines
