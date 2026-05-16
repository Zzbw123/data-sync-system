import { apiRequest, downloadApiFile } from "./client";

export type ChartType = "line" | "bar" | "scatter" | "heatmap";
export type ChartSourceType = "dataset" | "experiment_result";

export type ChartRecord = {
  id: string;
  project_id: string;
  experiment_id?: string | null;
  source_type: ChartSourceType;
  source_id: string;
  creator_id?: string | null;
  chart_type: ChartType;
  title: string;
  config_json: string;
  image_path: string;
  file_format: "png";
  width: number;
  height: number;
  dpi: number;
  created_at: string;
};

export type ChartCreatePayload = {
  source_type: ChartSourceType;
  source_id: string;
  chart_type: ChartType;
  x_column: string;
  y_column: string;
  value_column?: string;
  title: string;
  x_label?: string;
  y_label?: string;
  width?: number;
  height?: number;
  dpi?: number;
};

export function fetchCharts() {
  return apiRequest<ChartRecord[]>("/api/charts");
}

export function fetchChartColumns(source_type: ChartSourceType, source_id: string) {
  const params = new URLSearchParams({ source_type, source_id });
  return apiRequest<{ source_type: ChartSourceType; source_id: string; columns: string[] }>(
    `/api/charts/source-columns?${params.toString()}`
  );
}

export function createChart(payload: ChartCreatePayload) {
  return apiRequest<{ message: string; chart: ChartRecord }>("/api/charts", {
    method: "POST",
    body: JSON.stringify(payload)
  });
}

export function deleteChart(chartId: string) {
  return apiRequest<{ message: string }>(`/api/charts/${encodeURIComponent(chartId)}`, {
    method: "DELETE"
  });
}

export function downloadChart(chartId: string) {
  return downloadApiFile(`/api/charts/${encodeURIComponent(chartId)}/download`, `${chartId}.png`);
}
