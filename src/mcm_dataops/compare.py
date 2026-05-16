"""Experiment comparison logic."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

import pandas as pd

from mcm_dataops.database import fetch_dataset_by_id, fetch_experiment_by_id
from mcm_dataops.utils import (
    compute_sha256,
    json_dumps,
    json_loads,
    load_tabular_data,
    load_yaml_file,
)


@dataclass
class DataConsistencyCheck:
    """Data-version consistency result for one or more experiment runs."""

    run_to_data_id: dict[str, str]

    @property
    def run_ids(self) -> list[str]:
        """Return run IDs in the original evaluation order."""

        return list(self.run_to_data_id.keys())

    @property
    def unique_data_ids(self) -> list[str]:
        """Return unique dataset IDs in first-seen order."""

        return list(dict.fromkeys(self.run_to_data_id.values()))

    @property
    def is_consistent(self) -> bool:
        """Return whether all runs point to the same dataset ID."""

        return len(self.unique_data_ids) <= 1

    @property
    def summary_message(self) -> str:
        """Return a compact summary message."""

        if not self.run_to_data_id:
            return "Data consistency check: no runs provided."

        if self.is_consistent:
            return (
                "Data consistency check: PASS. "
                f"All selected runs reference data_id {self.unique_data_ids[0]}."
            )

        return (
            "WARNING: Multiple data_id values detected across the selected runs. "
            "These experiments cannot be compared fairly directly "
            "(这些实验不能直接公平比较)."
        )

    @property
    def warning_message(self) -> str | None:
        """Return a strong warning if the runs use multiple datasets."""

        if self.is_consistent:
            return None

        mapping_text = ", ".join(
            f"{run_id}={data_id}" for run_id, data_id in self.run_to_data_id.items()
        )
        unique_text = ", ".join(self.unique_data_ids)
        return "\n".join(
            [
                "WARNING: Multiple data_id values detected across the selected runs.",
                f"run_id -> data_id: {mapping_text}",
                f"unique data_id values: {unique_text}",
                "These experiments cannot be compared fairly directly "
                "(这些实验不能直接公平比较).",
            ]
        )

    def to_markdown_warning_lines(self) -> list[str]:
        """Return a Markdown warning block for reports."""

        if self.is_consistent:
            return []

        mapping_text = ", ".join(
            f"`{run_id}` -> `{data_id}`" for run_id, data_id in self.run_to_data_id.items()
        )
        unique_text = ", ".join(f"`{data_id}`" for data_id in self.unique_data_ids)
        return [
            "> WARNING: Multiple `data_id` values are referenced in this report.",
            f"> run_id -> data_id: {mapping_text}",
            f"> unique data_id values: {unique_text}",
            "> These experiments cannot be compared fairly directly "
            "(这些实验不能直接公平比较).",
            "",
        ]


@dataclass
class RunComparisonResult:
    """Structured result for comparing two imported runs."""

    run_id_1: str
    run_id_2: str
    consistency_check: DataConsistencyCheck
    warnings: list[str]
    text: str


def compare_runs(
    run_id_1: str,
    run_id_2: str,
    project_root: Path | None = None,
) -> str:
    """Compare metrics, config, and predictions between two runs."""

    return build_run_comparison(run_id_1, run_id_2, project_root).text


def build_run_comparison(
    run_id_1: str,
    run_id_2: str,
    project_root: Path | None = None,
) -> RunComparisonResult:
    """Build a structured comparison result for two runs."""

    experiments = load_experiment_records([run_id_1, run_id_2], project_root)
    first, second = experiments
    consistency_check = build_data_consistency_check(experiments)
    dataset_status_warnings = build_dataset_status_warnings(experiments, project_root)

    first_metrics = json_loads(first["metrics"], default={}) or {}
    second_metrics = json_loads(second["metrics"], default={}) or {}
    first_config = _load_config_from_record(first)
    second_config = _load_config_from_record(second)

    lines = [f"Experiment diff: {run_id_1} -> {run_id_2}", ""]
    if consistency_check.is_consistent:
        lines.append(consistency_check.summary_message)
    else:
        lines.extend(consistency_check.warning_message.splitlines())
    if dataset_status_warnings:
        lines.append("")
        lines.extend(dataset_status_warnings)

    lines.extend(
        [
            "",
            (
                f"Run 1: data_id={first['data_id']}, "
                f"experiment_name={first['experiment_name']}, model_name={first['model_name']}"
            ),
            (
                f"Run 2: data_id={second['data_id']}, "
                f"experiment_name={second['experiment_name']}, model_name={second['model_name']}"
            ),
            "",
            "Metrics diff:",
        ]
    )
    lines.extend(_format_metrics_diff(first_metrics, second_metrics))
    lines.append("")
    lines.append("Config diff:")
    lines.extend(_format_config_diff(first_config, second_config))
    lines.append("")
    lines.append("Predictions diff:")
    lines.extend(
        _format_predictions_diff(first.get("predictions_path"), second.get("predictions_path"))
    )

    return RunComparisonResult(
        run_id_1=run_id_1,
        run_id_2=run_id_2,
        consistency_check=consistency_check,
        warnings=_merge_warning_messages(
            consistency_check.warning_message,
            dataset_status_warnings,
        ),
        text="\n".join(lines),
    )


def load_experiment_records(
    run_ids: Sequence[str],
    project_root: Path | None = None,
) -> list[dict[str, Any]]:
    """Load experiment records by run ID and fail clearly if any are missing."""

    experiments: list[dict[str, Any]] = []
    for run_id in run_ids:
        experiment = fetch_experiment_by_id(run_id, project_root)
        if experiment is None:
            raise ValueError(f"Experiment run ID not found: {run_id}")
        experiments.append(experiment)

    return experiments


def build_data_consistency_check(
    experiments: Sequence[dict[str, Any]],
) -> DataConsistencyCheck:
    """Build a data-version consistency check from experiment records."""

    run_to_data_id = {
        str(experiment["run_id"]): str(experiment["data_id"]) for experiment in experiments
    }
    return DataConsistencyCheck(run_to_data_id=run_to_data_id)


def check_experiment_data_consistency(
    run_ids: Sequence[str],
    project_root: Path | None = None,
) -> DataConsistencyCheck:
    """Check whether the given runs all reference the same dataset ID."""

    return build_data_consistency_check(load_experiment_records(run_ids, project_root))


def build_dataset_status_warnings(
    experiments: Sequence[dict[str, Any]],
    project_root: Path | None = None,
) -> list[str]:
    """Return warning lines when runs reference deprecated dataset versions."""

    deprecated_references = _collect_deprecated_dataset_references(experiments, project_root)
    if not deprecated_references:
        return []

    lines = ["WARNING: Deprecated dataset versions are referenced by the selected runs."]
    for reference in deprecated_references:
        run_ids = ", ".join(reference["run_ids"])
        lines.append(
            f"Dataset {reference['data_id']} is deprecated and is used by run(s): {run_ids}. "
            f"reason: {reference['reason']}"
        )
    return lines


def build_dataset_status_markdown_warning_lines(
    experiments: Sequence[dict[str, Any]],
    project_root: Path | None = None,
) -> list[str]:
    """Return Markdown warning lines for deprecated dataset bindings."""

    deprecated_references = _collect_deprecated_dataset_references(experiments, project_root)
    if not deprecated_references:
        return []

    lines = ["> WARNING: Deprecated dataset versions are referenced in this report."]
    for reference in deprecated_references:
        run_ids = ", ".join(f"`{run_id}`" for run_id in reference["run_ids"])
        lines.append(
            f"> Dataset `{reference['data_id']}` is deprecated and is used by run(s): "
            f"{run_ids}. reason: {reference['reason']}"
        )
    lines.append("")
    return lines


def _load_config_from_record(record: dict[str, Any]) -> dict[str, Any]:
    """Load config.yaml for one experiment record."""

    config_path = Path(record["config_path"]).resolve()
    payload = load_yaml_file(config_path)
    if not isinstance(payload, dict):
        raise ValueError(f"config.yaml must contain an object: {config_path}")
    return payload


def _collect_deprecated_dataset_references(
    experiments: Sequence[dict[str, Any]],
    project_root: Path | None = None,
) -> list[dict[str, Any]]:
    """Group deprecated dataset references by data ID."""

    grouped: dict[str, dict[str, Any]] = {}
    for experiment in experiments:
        data_id = str(experiment["data_id"])
        dataset = fetch_dataset_by_id(data_id, project_root)
        if dataset is None or dataset.get("status") != "deprecated":
            continue

        if data_id not in grouped:
            grouped[data_id] = {
                "data_id": data_id,
                "reason": dataset.get("status_reason") or "No reason provided.",
                "run_ids": [],
            }
        grouped[data_id]["run_ids"].append(str(experiment["run_id"]))

    return list(grouped.values())


def _merge_warning_messages(
    consistency_warning: str | None,
    dataset_status_warnings: list[str],
) -> list[str]:
    """Merge comparison warnings into one ordered list."""

    warnings: list[str] = []
    if consistency_warning:
        warnings.append(consistency_warning)
    if dataset_status_warnings:
        warnings.append("\n".join(dataset_status_warnings))
    return warnings


def _format_metrics_diff(
    first_metrics: dict[str, Any],
    second_metrics: dict[str, Any],
) -> list[str]:
    """Return human-readable metric differences."""

    lines: list[str] = []
    all_keys = list(dict.fromkeys([*first_metrics.keys(), *second_metrics.keys()]))

    for key in all_keys:
        if key not in first_metrics:
            lines.append(f"- Added metric: {key}={second_metrics[key]}")
            continue
        if key not in second_metrics:
            lines.append(f"- Removed metric: {key} (was {first_metrics[key]})")
            continue

        first_value = first_metrics[key]
        second_value = second_metrics[key]
        if isinstance(first_value, (int, float)) and isinstance(second_value, (int, float)):
            delta = second_value - first_value
            lines.append(f"- {key}: {first_value} -> {second_value} (delta {delta:+.6g})")
        elif first_value == second_value:
            lines.append(f"- {key}: unchanged ({first_value})")
        else:
            lines.append(f"- {key}: {first_value} -> {second_value}")

    return lines or ["- No metrics found in either run."]


def _format_config_diff(
    first_config: dict[str, Any],
    second_config: dict[str, Any],
) -> list[str]:
    """Return human-readable config differences."""

    lines: list[str] = []
    all_keys = list(dict.fromkeys([*first_config.keys(), *second_config.keys()]))

    for key in all_keys:
        if key not in first_config:
            lines.append(f"- Added key: {key}={_render_value(second_config[key])}")
            continue
        if key not in second_config:
            lines.append(f"- Removed key: {key} (was {_render_value(first_config[key])})")
            continue

        first_value = first_config[key]
        second_value = second_config[key]
        if _render_value(first_value) == _render_value(second_value):
            continue
        lines.append(
            f"- {key}: {_render_value(first_value)} -> {_render_value(second_value)}"
        )

    return lines or ["- No config differences."]


def _format_predictions_diff(
    predictions_path_1: str | None,
    predictions_path_2: str | None,
) -> list[str]:
    """Return human-readable prediction file differences."""

    if not predictions_path_1 and not predictions_path_2:
        return ["- Neither run includes predictions.csv."]
    if not predictions_path_1:
        return ["- Run 1 has no predictions.csv; run 2 does."]
    if not predictions_path_2:
        return ["- Run 2 has no predictions.csv; run 1 does."]

    path_1 = Path(predictions_path_1).resolve()
    path_2 = Path(predictions_path_2).resolve()
    if not path_1.is_file():
        return [f"- Run 1 predictions file is missing on disk: {path_1}"]
    if not path_2.is_file():
        return [f"- Run 2 predictions file is missing on disk: {path_2}"]

    sha1 = compute_sha256(path_1)
    sha2 = compute_sha256(path_2)
    frame_1 = load_tabular_data(path_1)
    frame_2 = load_tabular_data(path_2)

    lines = [
        f"- SHA256: {'same' if sha1 == sha2 else 'different'}",
        f"- Rows: {len(frame_1)} -> {len(frame_2)} (delta {len(frame_2) - len(frame_1)})",
        (
            f"- Columns: {len(frame_1.columns)} -> {len(frame_2.columns)} "
            f"(delta {len(frame_2.columns) - len(frame_1.columns)})"
        ),
        (
            f"- Added columns: "
            f"{_render_list([col for col in frame_2.columns if col not in frame_1.columns])}"
        ),
        (
            f"- Removed columns: "
            f"{_render_list([col for col in frame_1.columns if col not in frame_2.columns])}"
        ),
    ]

    rowwise_summary = _build_rowwise_prediction_diff(frame_1, frame_2)
    lines.extend(rowwise_summary)
    return lines


def _build_rowwise_prediction_diff(
    frame_1: pd.DataFrame,
    frame_2: pd.DataFrame,
) -> list[str]:
    """Build row-wise prediction comparisons when alignment is possible."""

    shared_columns = [column for column in frame_1.columns if column in frame_2.columns]
    if not shared_columns:
        return ["- No shared prediction columns, so row-wise comparison is unavailable."]

    if len(frame_1) != len(frame_2):
        return ["- Row-wise comparison skipped because predictions have different row counts."]

    numeric_shared_columns = [
        column
        for column in shared_columns
        if pd.api.types.is_numeric_dtype(frame_1[column])
        and pd.api.types.is_numeric_dtype(frame_2[column])
    ]
    if not numeric_shared_columns:
        return ["- No shared numeric prediction columns for row-wise comparison."]

    lines = []
    for column in numeric_shared_columns:
        series_1 = pd.to_numeric(frame_1[column], errors="coerce")
        series_2 = pd.to_numeric(frame_2[column], errors="coerce")
        valid_mask = ~(series_1.isna() | series_2.isna())
        if not valid_mask.any():
            lines.append(f"- {column}: no overlapping numeric values to compare")
            continue

        differences = (series_2[valid_mask] - series_1[valid_mask]).abs()
        mean_abs_diff = float(differences.mean())
        max_abs_diff = float(differences.max())
        exact_matches = int((differences == 0).sum())
        total_compared = int(valid_mask.sum())
        lines.append(
            f"- {column}: mean_abs_diff={mean_abs_diff:.6g}, "
            f"max_abs_diff={max_abs_diff:.6g}, "
            f"exact_matches={exact_matches}/{total_compared}"
        )
    return lines


def _render_list(items: list[Any]) -> str:
    """Render a short list summary."""

    if not items:
        return "-"
    return ", ".join(str(item) for item in items)


def _render_value(value: Any) -> str:
    """Render config values consistently for diffs."""

    if isinstance(value, (dict, list, tuple)):
        return json_dumps(value)
    return str(value)
