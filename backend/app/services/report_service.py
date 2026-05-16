"""Evidence-chain report export service."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.core.config import REPORTS_DIR
from app.core.database import current_timestamp, get_connection, row_to_dict
from app.services.chart_service import get_chart
from app.services.compare_service import compare_experiments
from app.services.data_registry import get_dataset
from app.services.experiment_registry import get_experiment


def export_evidence_report(
    experiment_ids: list[str],
    export_path: str | Path | None = None,
    chart_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Export a markdown evidence-chain summary for paper drafting."""

    normalized_ids = [experiment_id.strip() for experiment_id in experiment_ids if experiment_id.strip()]
    if not normalized_ids:
        raise ValueError("请至少选择一个实验导出证据链")

    experiments = [get_experiment(experiment_id) for experiment_id in normalized_ids]
    datasets = {experiment["dataset_id"]: get_dataset(str(experiment["dataset_id"])) for experiment in experiments}
    comparison = compare_experiments(normalized_ids) if len(normalized_ids) >= 2 else None
    charts, chart_warnings = _resolve_report_charts(chart_ids or [])
    output_path = (
        Path(export_path).expanduser().resolve()
        if export_path
        else REPORTS_DIR / f"evidence_{current_timestamp().replace(':', '').replace('-', '')}.md"
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    content = _render_markdown(experiments, datasets, comparison, charts, chart_warnings)
    output_path.write_text(content, encoding="utf-8")

    content_summary = (
        f"导出 {len(experiments)} 个实验、{len(datasets)} 个数据版本、"
        f"{len(charts)} 张图表的论文证据链摘要。"
    )
    with get_connection() as connection:
        cursor = connection.execute(
            """
            INSERT INTO evidence_exports (export_path, created_at, content_summary)
            VALUES (?, ?, ?)
            """,
            (str(output_path), current_timestamp(), content_summary),
        )
        export_id = cursor.lastrowid
        connection.commit()

    return {
        "id": export_id,
        "export_path": str(output_path),
        "content_summary": content_summary,
        "message": "论文证据链摘要已导出。",
    }


def get_evidence_export(export_id: int) -> dict[str, Any]:
    """Return one evidence export record."""

    with get_connection() as connection:
        row = connection.execute("SELECT * FROM evidence_exports WHERE id = ?", (export_id,)).fetchone()
    record = row_to_dict(row)
    if record is None:
        raise ValueError(f"没有找到证据链导出记录：{export_id}")
    return record


def get_evidence_export_file_path(export_id: int) -> Path:
    """Return the exported markdown file path for browser download."""

    export_record = get_evidence_export(export_id)
    file_path = Path(str(export_record["export_path"])).expanduser().resolve()
    if not file_path.is_file():
        raise FileNotFoundError(f"证据链摘要文件不存在，可能被移动或删除：{file_path}")
    return file_path


def _render_markdown(
    experiments: list[dict[str, Any]],
    datasets: dict[str, dict[str, Any]],
    comparison: dict[str, Any] | None,
    charts: list[dict[str, Any]],
    chart_warnings: list[str],
) -> str:
    """Render the first-version evidence chain markdown."""

    lines = [
        "# 数据一致性与实验证据链摘要",
        "",
        f"- 生成时间：`{current_timestamp()}`",
        f"- 实验数量：`{len(experiments)}`",
        f"- 数据版本数量：`{len(datasets)}`",
        f"- 图表数量：`{len(charts)}`",
        "",
        "## 数据版本",
        "",
    ]
    for dataset in datasets.values():
        lines.extend(
            [
                f"### {dataset['id']} / {dataset['name']}",
                f"- 文件路径：`{dataset['file_path']}`",
                f"- 文件类型：`{dataset['file_type']}`",
                f"- SHA256：`{dataset['file_hash']}`",
                f"- 行列规模：`{dataset['rows_count']} x {dataset['columns_count']}`",
                f"- 字段：`{', '.join(dataset.get('columns', []))}`",
                f"- 登记时间：`{dataset['registered_at']}`",
                f"- 备注：{dataset.get('note') or '-'}",
                "",
            ]
        )

    lines.extend(["## 实验结果", ""])
    for experiment in experiments:
        lines.extend(
            [
                f"### {experiment['id']} / {experiment['name']}",
                f"- 绑定数据版本：`{experiment['dataset_id']}`",
                f"- 实验目录：`{experiment['experiment_path']}`",
                f"- 配置文件：`{experiment['config_path']}`",
                f"- 结果表：`{experiment.get('result_table_path') or '-'}`",
                f"- 图表目录：`{experiment.get('figures_dir') or '-'}`",
                f"- 实验说明：`{experiment.get('summary_path') or '-'}`",
                f"- 导入时间：`{experiment['imported_at']}`",
                "- 指标：",
            ]
        )
        metrics = experiment.get("metrics") or {}
        if metrics:
            lines.extend(f"  - `{name}`：`{value}`" for name, value in metrics.items())
        else:
            lines.append("  - 暂无指标")
        lines.append("")

    if comparison is not None:
        lines.extend(["## 多实验对比", ""])
        if comparison["warnings"]:
            lines.extend(f"> {warning}" for warning in comparison["warnings"])
            lines.append("")
        lines.append(f"- 数据版本一致：`{'是' if comparison['data_consistent'] else '否'}`")
        lines.append(f"- 涉及数据版本：`{', '.join(comparison['dataset_ids'])}`")
        for row in comparison["metrics"]:
            values = "；".join(f"{experiment_id}={value}" for experiment_id, value in row["values"].items())
            lines.append(f"- `{row['metric_name']}`：{values}")
        lines.append("")

    if charts or chart_warnings:
        lines.extend(["## 图表证据链", ""])
        for warning in chart_warnings:
            lines.append(f"> {warning}")
        if chart_warnings:
            lines.append("")
        for chart in charts:
            _append_chart_markdown(lines, chart)

    lines.extend(
        [
            "## 论文引用提醒",
            "",
            "- 数据描述应引用对应数据版本 ID 与 SHA256。",
            "- 指标表应引用实验 ID、配置文件和 metrics.json 来源。",
            "- 多实验对比若出现多个数据版本，应在论文中说明不可直接公平比较或重新统一数据版本。",
            "- 图表进入论文前，应核对图表来源、关联实验和生成配置是否完整。",
            "",
        ]
    )
    return "\n".join(lines)


def _append_chart_markdown(lines: list[str], chart: dict[str, Any]) -> None:
    """Append one chart block to report markdown."""

    config = _parse_chart_config(chart)
    source = config.get("source") if isinstance(config.get("source"), dict) else {}
    image_path = Path(str(chart.get("image_path") or "")).expanduser()
    image_exists = image_path.is_file()
    lines.extend(
        [
            f"### {chart['id']} / {chart['title']}",
            f"- 图表类型：`{chart['chart_type']}`",
            f"- 数据来源：`{chart['source_type']}` / `{chart['source_id']}`",
            f"- 关联实验：`{chart.get('experiment_id') or source.get('experiment_id') or '-'}`",
            f"- 关联数据：`{source.get('dataset_id') or '-'}`",
            f"- 来源路径：`{source.get('source_path') or '-'}`",
            f"- 来源 hash：`{source.get('source_hash') or '-'}`",
            f"- 生成时间：`{chart['created_at']}`",
        ]
    )
    if image_exists:
        lines.extend(["", f"![{chart['title']}]({image_path.resolve()})", ""])
    else:
        lines.extend(["", f"> 图表文件不存在，已跳过图片嵌入：`{chart.get('image_path')}`", ""])


def _resolve_report_charts(chart_ids: list[str]) -> tuple[list[dict[str, Any]], list[str]]:
    """Resolve chart ids for report export without making reports depend on raw paths."""

    charts: list[dict[str, Any]] = []
    warnings: list[str] = []
    for chart_id in [value.strip() for value in chart_ids if value.strip()]:
        try:
            chart = get_chart(chart_id)
        except Exception as exc:
            warnings.append(f"图表 {chart_id} 无法读取，已跳过：{exc}")
            continue
        if not Path(str(chart.get("image_path") or "")).expanduser().is_file():
            warnings.append(f"图表 {chart_id} 的 PNG 文件不存在，报告将保留记录但不嵌入图片。")
        charts.append(chart)
    return charts, warnings


def _parse_chart_config(chart: dict[str, Any]) -> dict[str, Any]:
    """Parse chart config JSON safely for report rendering."""

    try:
        payload = json.loads(chart.get("config_json") or "{}")
    except json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, dict) else {}
