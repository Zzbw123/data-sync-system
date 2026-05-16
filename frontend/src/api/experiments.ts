import { apiRequest, downloadApiFile } from "./client";

export type Experiment = {
  id: string;
  name: string;
  experiment_path: string;
  dataset_id: string;
  config_path: string;
  result_table_path?: string | null;
  figures_dir?: string | null;
  summary_path?: string | null;
  imported_at: string;
  note?: string | null;
  metrics: Record<string, string | number | boolean | null>;
  warnings?: string[];
};

export type ExperimentImportPayload = {
  experiment_path: string;
  dataset_id: string;
  name?: string;
  note?: string;
};

export function importExperiment(payload: ExperimentImportPayload) {
  return apiRequest<{ message: string; experiment: Experiment }>("/api/experiments/import", {
    method: "POST",
    body: JSON.stringify(payload)
  });
}

export function uploadExperiment(files: File[], payload: { dataset_id: string; name?: string; note?: string }) {
  const formData = new FormData();
  files.forEach((file) => {
    formData.append("files", file, file.webkitRelativePath || file.name);
  });
  formData.append("dataset_id", payload.dataset_id);
  if (payload.name) formData.append("name", payload.name);
  if (payload.note) formData.append("note", payload.note);

  return apiRequest<{ message: string; experiment: Experiment }>("/api/experiments/upload", {
    method: "POST",
    body: formData
  });
}

export function fetchExperiments() {
  return apiRequest<Experiment[]>("/api/experiments");
}

export type ExperimentDownloadKind = "config" | "result_table" | "summary";

export function experimentDownloadUrl(experimentId: string, fileKind: ExperimentDownloadKind) {
  return `/api/experiments/${encodeURIComponent(experimentId)}/download/${fileKind}`;
}

export function downloadExperimentFile(experimentId: string, fileKind: ExperimentDownloadKind) {
  return downloadApiFile(experimentDownloadUrl(experimentId, fileKind), `${experimentId}-${fileKind}`);
}
