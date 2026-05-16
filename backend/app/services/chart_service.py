"""Chart generation service using pandas and matplotlib PNG output."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from uuid import uuid4

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from fastapi import HTTPException, status

from app.core.config import CHARTS_DIR, DEFAULT_PROJECT_ID
from app.core.database import current_timestamp, get_connection, row_to_dict, rows_to_dicts
from app.services.data_registry import get_dataset
from app.services.experiment_registry import get_experiment
from app.services.permission_service import can_delete_owned_resource


VALID_SOURCE_TYPES = {"dataset", "experiment_result"}
VALID_CHART_TYPES = {"line", "bar", "scatter", "heatmap"}


def list_charts() -> list[dict[str, Any]]:
    """Return generated charts."""

    with get_connection() as connection:
        rows = connection.execute("SELECT * FROM charts ORDER BY created_at DESC, id DESC").fetchall()
    return rows_to_dicts(rows)


def get_chart(chart_id: str) -> dict[str, Any]:
    """Return one chart or fail clearly."""

    with get_connection() as connection:
        row = connection.execute("SELECT * FROM charts WHERE id = ?", (chart_id,)).fetchone()
    record = row_to_dict(row)
    if record is None:
        raise ValueError(f"没有找到图表：{chart_id}")
    return record


def get_chart_file_path(chart_id: str) -> Path:
    """Return the chart PNG path for download."""

    chart = get_chart(chart_id)
    image_path = Path(str(chart["image_path"])).expanduser().resolve()
    if not image_path.is_file():
        raise FileNotFoundError(f"图表文件不存在，可能已被移动或删除：{image_path}")
    return image_path


def get_source_columns(source_type: str, source_id: str) -> dict[str, Any]:
    """Return available columns for a dataset or experiment result table."""

    dataframe, _ = load_source_dataframe(source_type, source_id)
    return {
        "source_type": source_type,
        "source_id": source_id,
        "columns": [str(column) for column in dataframe.columns.tolist()],
    }


def create_chart(payload: dict[str, Any], current_user: dict[str, Any] | None) -> dict[str, Any]:
    """Create a first-version paper-ready PNG chart."""

    source_type = str(payload["source_type"])
    chart_type = str(payload["chart_type"])
    if source_type not in VALID_SOURCE_TYPES:
        raise ValueError("source_type 只能是 dataset 或 experiment_result")
    if chart_type not in VALID_CHART_TYPES:
        raise ValueError("chart_type 只能是 line、bar、scatter 或 heatmap")

    dataframe, source_meta = load_source_dataframe(source_type, str(payload["source_id"]))
    x_column = str(payload["x_column"])
    y_column = str(payload["y_column"])
    value_column = str(payload.get("value_column") or "") or None
    validate_chart_columns(dataframe, chart_type, x_column, y_column, value_column)

    selected_columns = [x_column, y_column] + ([value_column] if value_column else [])
    plot_frame = dataframe[selected_columns].dropna()
    if plot_frame.empty:
        raise ValueError("选择的列没有可绘制数据，请更换列或检查缺失值。")

    width = int(payload.get("width") or 1200)
    height = int(payload.get("height") or 800)
    dpi = int(payload.get("dpi") or 150)
    chart_id = f"CHART_{uuid4().hex[:12]}"
    output_dir = CHARTS_DIR / chart_id
    output_dir.mkdir(parents=True, exist_ok=True)
    image_path = output_dir / "chart.png"
    config = {
        "x_column": x_column,
        "y_column": y_column,
        "value_column": value_column,
        "x_label": payload.get("x_label") or x_column,
        "y_label": payload.get("y_label") or y_column,
        "note": payload.get("note"),
        "source": source_meta,
        "template": "matplotlib_publication_png_v1",
    }

    render_chart_png(
        plot_frame,
        chart_type=chart_type,
        x_column=x_column,
        y_column=y_column,
        value_column=value_column,
        title=str(payload["title"]),
        x_label=str(config["x_label"]),
        y_label=str(config["y_label"]),
        width=width,
        height=height,
        dpi=dpi,
        output_path=image_path,
    )

    record = {
        "id": chart_id,
        "project_id": DEFAULT_PROJECT_ID,
        "experiment_id": source_meta.get("experiment_id"),
        "source_type": source_type,
        "source_id": str(payload["source_id"]),
        "creator_id": current_user.get("id") if current_user else None,
        "chart_type": chart_type,
        "title": str(payload["title"]).strip(),
        "config_json": json.dumps(config, ensure_ascii=False),
        "image_path": str(image_path.resolve()),
        "file_format": "png",
        "width": width,
        "height": height,
        "dpi": dpi,
        "created_at": current_timestamp(),
    }
    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO charts (
                id, project_id, experiment_id, source_type, source_id, creator_id,
                chart_type, title, config_json, image_path, file_format,
                width, height, dpi, created_at
            ) VALUES (
                :id, :project_id, :experiment_id, :source_type, :source_id, :creator_id,
                :chart_type, :title, :config_json, :image_path, :file_format,
                :width, :height, :dpi, :created_at
            )
            """,
            record,
        )
        connection.commit()
    return record


def validate_chart_columns(
    dataframe: pd.DataFrame,
    chart_type: str,
    x_column: str,
    y_column: str,
    value_column: str | None,
) -> None:
    """Validate source columns before rendering."""

    if x_column not in dataframe.columns:
        raise ValueError(f"x 列不存在：{x_column}")
    if y_column not in dataframe.columns:
        raise ValueError(f"y 列不存在：{y_column}")
    if chart_type == "heatmap":
        if not value_column:
            raise ValueError("热力图必须选择数值列")
        if value_column not in dataframe.columns:
            raise ValueError(f"数值列不存在：{value_column}")


def delete_chart(chart_id: str, current_user: dict[str, Any] | None) -> str:
    """Delete a chart record and PNG if permissions allow it."""

    chart = get_chart(chart_id)
    if not can_delete_owned_resource(current_user, chart.get("creator_id"), str(chart["project_id"])):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="只能删除自己创建的图表，owner 可删除项目内全部图表。")

    image_path = Path(str(chart["image_path"])).expanduser().resolve()
    with get_connection() as connection:
        connection.execute("DELETE FROM charts WHERE id = ?", (chart_id,))
        connection.commit()
    if image_path.exists():
        image_path.unlink(missing_ok=True)
    return f"图表已删除：{chart_id}"


def load_source_dataframe(source_type: str, source_id: str) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Load a chart source and return dataframe plus trace metadata."""

    if source_type == "dataset":
        dataset = get_dataset(source_id)
        path = Path(str(dataset["file_path"])).expanduser().resolve()
        return load_table(path), {
            "source_type": source_type,
            "source_id": source_id,
            "dataset_id": source_id,
            "source_path": str(path),
            "source_hash": dataset.get("file_hash"),
        }
    if source_type == "experiment_result":
        experiment = get_experiment(source_id)
        result_path = experiment.get("result_table_path")
        if not result_path:
            raise ValueError(f"实验没有可用于绘图的结果表：{source_id}")
        path = Path(str(result_path)).expanduser().resolve()
        return load_table(path), {
            "source_type": source_type,
            "source_id": source_id,
            "experiment_id": source_id,
            "dataset_id": experiment.get("dataset_id"),
            "source_path": str(path),
        }
    raise ValueError("source_type 只能是 dataset 或 experiment_result")


def load_table(path: Path) -> pd.DataFrame:
    """Load CSV or Excel data with pandas."""

    if not path.is_file():
        raise FileNotFoundError(f"图表数据源文件不存在：{path}")
    try:
        if path.suffix.lower() == ".csv":
            return pd.read_csv(path)
        if path.suffix.lower() == ".xls":
            return pd.read_excel(path, engine="xlrd")
        return pd.read_excel(path, engine="openpyxl")
    except Exception as exc:
        raise ValueError(f"无法读取图表数据源，请确认 CSV/Excel 格式正确：{path}") from exc


def render_chart_png(
    dataframe: pd.DataFrame,
    *,
    chart_type: str,
    x_column: str,
    y_column: str,
    value_column: str | None,
    title: str,
    x_label: str,
    y_label: str,
    width: int,
    height: int,
    dpi: int,
    output_path: Path,
) -> None:
    """Render a restrained publication-style PNG chart."""

    plt.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": ["Arial", "Microsoft YaHei", "DejaVu Sans", "sans-serif"],
            "font.size": 9,
            "axes.spines.right": False,
            "axes.spines.top": False,
            "axes.linewidth": 0.8,
            "legend.frameon": False,
        }
    )
    fig_width = width / dpi
    fig_height = height / dpi
    fig, ax = plt.subplots(figsize=(fig_width, fig_height), dpi=dpi)
    color = "#2563eb"
    accent = "#f97316"

    if chart_type == "line":
        ax.plot(dataframe[x_column], dataframe[y_column], color=color, linewidth=1.8, marker="o", markersize=3.2)
    elif chart_type == "bar":
        ax.bar(dataframe[x_column].astype(str), dataframe[y_column], color=color, alpha=0.88)
        ax.tick_params(axis="x", labelrotation=35)
    elif chart_type == "scatter":
        ax.scatter(dataframe[x_column], dataframe[y_column], color=accent, alpha=0.78, s=28, edgecolors="none")
    elif chart_type == "heatmap":
        render_heatmap(fig, ax, dataframe, x_column, y_column, value_column)
    else:
        raise ValueError("chart_type 只能是 line、bar、scatter 或 heatmap")

    ax.set_title(title, loc="left", fontweight="bold", pad=10)
    ax.set_xlabel(x_label)
    ax.set_ylabel(y_label)
    if chart_type != "heatmap":
        ax.grid(axis="y", color="#e5e7eb", linewidth=0.7)
    fig.tight_layout()
    fig.savefig(output_path, format="png", dpi=dpi, bbox_inches="tight")
    plt.close(fig)


def render_heatmap(
    fig,
    ax,
    dataframe: pd.DataFrame,
    x_column: str,
    y_column: str,
    value_column: str | None,
) -> None:
    """Render a heatmap from x/y/value columns using a mean pivot."""

    if not value_column:
        raise ValueError("热力图必须选择数值列")
    numeric_values = pd.to_numeric(dataframe[value_column], errors="coerce")
    heatmap_frame = dataframe.assign(__heatmap_value=numeric_values).dropna(subset=["__heatmap_value"])
    pivot = heatmap_frame.pivot_table(
        index=y_column,
        columns=x_column,
        values="__heatmap_value",
        aggfunc="mean",
    )
    if pivot.empty:
        raise ValueError("热力图透视表为空，请检查 x/y/value 列。")

    image = ax.imshow(pivot.to_numpy(dtype=float), aspect="auto", cmap="YlGnBu")
    ax.set_xticks(range(len(pivot.columns)))
    ax.set_xticklabels([str(value) for value in pivot.columns], rotation=35, ha="right")
    ax.set_yticks(range(len(pivot.index)))
    ax.set_yticklabels([str(value) for value in pivot.index])
    colorbar = fig.colorbar(image, ax=ax, fraction=0.046, pad=0.04)
    colorbar.set_label(value_column)
