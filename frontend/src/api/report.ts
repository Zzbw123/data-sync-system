import { apiRequest, downloadApiFile } from "./client";

export type ReportExportResult = {
  id: number | null;
  export_path: string;
  content_summary: string;
  message: string;
};

export function exportReport(experiment_ids: string[], export_path?: string, chart_ids: string[] = []) {
  return apiRequest<ReportExportResult>("/api/report/export", {
    method: "POST",
    body: JSON.stringify({ experiment_ids, export_path: export_path || null, chart_ids })
  });
}

export function reportDownloadUrl(exportId: number) {
  return `/api/report/exports/${exportId}/download`;
}

export function downloadReport(exportId: number) {
  return downloadApiFile(reportDownloadUrl(exportId), `evidence-${exportId}.md`);
}
