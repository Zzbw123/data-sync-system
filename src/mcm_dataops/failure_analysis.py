"""Prediction-error analysis helpers for experiment failure cases."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from mcm_dataops.database import fetch_experiment_by_id
from mcm_dataops.utils import current_timestamp, format_table, load_tabular_data, write_text_file

REQUIRED_PREDICTION_COLUMNS = ("y_true", "y_pred")
TIME_COLUMN_CANDIDATES = ("timestamp", "time")


@dataclass
class FailureAnalysisResult:
    """Structured failure-analysis result for one experiment run."""

    run_id: str
    predictions_path: Path
    markdown_path: Path
    sample_count: int
    analyzed_row_count: int
    excluded_row_count: int
    zero_true_row_count: int
    time_column: str | None
    generated_at: str
    top_error_samples: list[dict[str, Any]]
    time_bucket_summary: list[dict[str, Any]]

    @property
    def has_time_summary(self) -> bool:
        """Return whether time-bucket statistics are available."""

        return bool(self.time_bucket_summary)


def generate_failure_analysis(
    run_id: str,
    project_root: Path | None = None,
) -> FailureAnalysisResult | None:
    """Analyze one run's predictions and write ``failure_analysis.md`` beside the run files."""

    experiment = fetch_experiment_by_id(run_id, project_root)
    if experiment is None:
        raise ValueError(f"Experiment run ID not found: {run_id}")

    predictions_path_value = experiment.get("predictions_path")
    if not predictions_path_value:
        return None

    predictions_path = Path(predictions_path_value).resolve()
    if not predictions_path.is_file():
        raise ValueError(f"Predictions file is missing on disk: {predictions_path}")

    run_dir = Path(experiment["config_path"]).resolve().parent
    markdown_path = run_dir / "failure_analysis.md"
    result = analyze_predictions_file(
        run_id,
        predictions_path,
        markdown_path=markdown_path,
    )
    write_text_file(markdown_path, build_failure_analysis_markdown(result))
    return result


def analyze_predictions_file(
    run_id: str,
    predictions_path: Path,
    *,
    markdown_path: Path,
) -> FailureAnalysisResult:
    """Analyze a predictions file and return a structured result."""

    frame = load_tabular_data(predictions_path).copy()
    _validate_prediction_columns(frame, predictions_path)

    working_frame = frame.reset_index().rename(columns={"index": "sample_index"})
    working_frame["y_true_numeric"] = pd.to_numeric(working_frame["y_true"], errors="coerce")
    working_frame["y_pred_numeric"] = pd.to_numeric(working_frame["y_pred"], errors="coerce")

    valid_mask = working_frame["y_true_numeric"].notna() & working_frame["y_pred_numeric"].notna()
    valid_frame = working_frame.loc[valid_mask].copy()
    excluded_row_count = int((~valid_mask).sum())

    if valid_frame.empty:
        raise ValueError(
            f"Predictions file does not contain any rows with numeric y_true/y_pred values: {predictions_path}"
        )

    valid_frame["error"] = valid_frame["y_pred_numeric"] - valid_frame["y_true_numeric"]
    valid_frame["abs_error"] = valid_frame["error"].abs()
    non_zero_true_mask = valid_frame["y_true_numeric"].abs() > 0
    valid_frame["relative_error"] = float("nan")
    valid_frame.loc[non_zero_true_mask, "relative_error"] = (
        valid_frame.loc[non_zero_true_mask, "abs_error"]
        / valid_frame.loc[non_zero_true_mask, "y_true_numeric"].abs()
    )

    time_column = _detect_time_column(valid_frame)
    if time_column is not None:
        valid_frame["time_bucket"] = _build_time_bucket_series(valid_frame[time_column])
    else:
        valid_frame["time_bucket"] = pd.NA

    top_error_frame = valid_frame.sort_values(
        by=["abs_error", "sample_index"],
        ascending=[False, True],
    ).head(20)
    top_error_samples = _prepare_top_error_samples(top_error_frame, time_column)
    time_bucket_summary = _build_time_bucket_summary(valid_frame, time_column)

    return FailureAnalysisResult(
        run_id=run_id,
        predictions_path=predictions_path,
        markdown_path=markdown_path,
        sample_count=len(frame),
        analyzed_row_count=len(valid_frame),
        excluded_row_count=excluded_row_count,
        zero_true_row_count=int((~non_zero_true_mask).sum()),
        time_column=time_column,
        generated_at=current_timestamp(),
        top_error_samples=top_error_samples,
        time_bucket_summary=time_bucket_summary,
    )


def build_failure_analysis_markdown(result: FailureAnalysisResult) -> str:
    """Render a structured failure-analysis result as Markdown."""

    top_sample_columns = list(result.top_error_samples[0].keys()) if result.top_error_samples else []
    top_sample_table = _format_section_table(result.top_error_samples, top_sample_columns)
    time_bucket_columns = list(result.time_bucket_summary[0].keys()) if result.time_bucket_summary else []
    time_bucket_table = _format_section_table(result.time_bucket_summary, time_bucket_columns)

    summary_lines = [
        f"# Failure Analysis for {result.run_id}",
        "",
        f"- Predictions file: `{result.predictions_path}`",
        f"- Analysis file: `{result.markdown_path}`",
        f"- Generated at: `{result.generated_at}`",
        f"- Total rows in predictions.csv: `{result.sample_count}`",
        f"- Rows used for numeric error analysis: `{result.analyzed_row_count}`",
        f"- Rows excluded due to non-numeric or missing y_true/y_pred: `{result.excluded_row_count}`",
        f"- Rows with y_true = 0 (relative_error unavailable): `{result.zero_true_row_count}`",
        f"- Time column used for bucketing: `{result.time_column or '-'}`",
        "",
        "## Error Definitions",
        "- `error = y_pred - y_true`",
        "- `abs_error = |error|`",
        "- `relative_error = abs_error / |y_true|` when `y_true != 0`",
        "",
        "## Top 20 Samples By Abs Error",
    ]

    if top_sample_table:
        summary_lines.extend(["```text", top_sample_table, "```"])
    else:
        summary_lines.append("- No analyzable samples found.")

    summary_lines.extend(["", "## Error By Time Bucket"])
    if time_bucket_table:
        summary_lines.extend(["```text", time_bucket_table, "```"])
    else:
        summary_lines.append("- No time or timestamp column available for bucketing.")

    summary_lines.append("")
    return "\n".join(summary_lines)


def _validate_prediction_columns(frame: pd.DataFrame, predictions_path: Path) -> None:
    """Ensure predictions.csv contains the required columns."""

    missing_columns = [
        column for column in REQUIRED_PREDICTION_COLUMNS if column not in frame.columns
    ]
    if missing_columns:
        raise ValueError(
            "predictions.csv must contain at least the columns: y_true, y_pred. "
            f"Missing columns: {', '.join(missing_columns)}. file: {predictions_path}"
        )


def _detect_time_column(frame: pd.DataFrame) -> str | None:
    """Return the first supported time column present in the predictions frame."""

    for column_name in TIME_COLUMN_CANDIDATES:
        if column_name in frame.columns:
            return column_name
    return None


def _build_time_bucket_series(series: pd.Series) -> pd.Series:
    """Build human-readable time buckets from a time-like series."""

    parsed = pd.to_datetime(series, errors="coerce")
    if parsed.notna().any():
        has_subdaily_component = (
            parsed.dt.hour.fillna(0).ne(0)
            | parsed.dt.minute.fillna(0).ne(0)
            | parsed.dt.second.fillna(0).ne(0)
        )
        if bool(has_subdaily_component.any()):
            return parsed.dt.strftime("%Y-%m-%d %H:00").fillna(series.astype(str))
        return parsed.dt.strftime("%Y-%m-%d").fillna(series.astype(str))
    return series.astype(str)


def _prepare_top_error_samples(
    frame: pd.DataFrame,
    time_column: str | None,
) -> list[dict[str, Any]]:
    """Prepare the top-error sample rows for Web and Markdown output."""

    preferred_columns = ["sample_index", "y_true", "y_pred", "error", "abs_error", "relative_error"]
    if time_column is not None and time_column not in preferred_columns:
        preferred_columns.append(time_column)

    remaining_columns = [
        column
        for column in frame.columns
        if column
        not in {
            "y_true_numeric",
            "y_pred_numeric",
            "time_bucket",
        }
        and column not in preferred_columns
    ]
    selected_columns = preferred_columns + remaining_columns

    records: list[dict[str, Any]] = []
    for _, row in frame[selected_columns].iterrows():
        record: dict[str, Any] = {}
        for column in selected_columns:
            value = row[column]
            if pd.isna(value):
                record[column] = None
            elif column in {"error", "abs_error", "relative_error"}:
                record[column] = round(float(value), 6)
            else:
                record[column] = value.item() if hasattr(value, "item") else value
        records.append(record)
    return records


def _build_time_bucket_summary(
    frame: pd.DataFrame,
    time_column: str | None,
) -> list[dict[str, Any]]:
    """Aggregate error statistics by time bucket when a time column exists."""

    if time_column is None:
        return []

    grouped = (
        frame.dropna(subset=["time_bucket"])
        .groupby("time_bucket", dropna=True)
        .agg(
            sample_count=("sample_index", "count"),
            mean_abs_error=("abs_error", "mean"),
            max_abs_error=("abs_error", "max"),
            mean_relative_error=("relative_error", "mean"),
        )
        .reset_index()
        .sort_values("time_bucket")
    )

    records: list[dict[str, Any]] = []
    for _, row in grouped.iterrows():
        records.append(
            {
                "time_bucket": row["time_bucket"],
                "sample_count": int(row["sample_count"]),
                "mean_abs_error": round(float(row["mean_abs_error"]), 6),
                "max_abs_error": round(float(row["max_abs_error"]), 6),
                "mean_relative_error": (
                    None if pd.isna(row["mean_relative_error"]) else round(float(row["mean_relative_error"]), 6)
                ),
            }
        )
    return records


def _format_section_table(rows: list[dict[str, Any]], ordered_columns: list[str]) -> str:
    """Format a list of dictionaries into a plain-text table section."""

    if not rows or not ordered_columns:
        return ""
    return format_table(
        rows,
        [(column, column) for column in ordered_columns],
    )
