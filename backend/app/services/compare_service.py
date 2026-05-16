"""Multi-experiment comparison service."""

from __future__ import annotations

from typing import Any

from app.services.experiment_registry import get_experiment


def compare_experiments(experiment_ids: list[str]) -> dict[str, Any]:
    """Compare metrics across two or more experiments."""

    normalized_ids = [experiment_id.strip() for experiment_id in experiment_ids if experiment_id.strip()]
    if len(normalized_ids) < 2:
        raise ValueError("请至少选择两个实验进行对比")

    experiments = [get_experiment(experiment_id) for experiment_id in normalized_ids]
    dataset_ids = [str(experiment["dataset_id"]) for experiment in experiments]
    unique_dataset_ids = list(dict.fromkeys(dataset_ids))
    metric_names = list(
        dict.fromkeys(
            metric_name
            for experiment in experiments
            for metric_name in experiment.get("metrics", {}).keys()
        )
    )
    metric_rows = []
    for metric_name in metric_names:
        values = {
            experiment["id"]: experiment.get("metrics", {}).get(metric_name)
            for experiment in experiments
        }
        metric_rows.append(
            {
                "metric_name": metric_name,
                "values": values,
                "numeric_delta": _numeric_delta(list(values.values())),
            }
        )

    warnings: list[str] = []
    if len(unique_dataset_ids) > 1:
        warnings.append("所选实验绑定了多个数据版本，不能直接作为公平对比结论，请先核对数据版本。")

    return {
        "experiment_ids": normalized_ids,
        "data_consistent": len(unique_dataset_ids) == 1,
        "dataset_ids": unique_dataset_ids,
        "metrics": metric_rows,
        "warnings": warnings,
        "message": "对比完成。" if not warnings else "对比完成，但存在需要队友核对的提醒。",
    }


def _numeric_delta(values: list[Any]) -> float | None:
    """Return last-first delta if all compared values are numeric."""

    if not values:
        return None
    try:
        numeric_values = [float(value) for value in values]
    except (TypeError, ValueError):
        return None
    return numeric_values[-1] - numeric_values[0]

