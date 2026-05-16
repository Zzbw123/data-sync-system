import { apiRequest, downloadApiFile } from "./client";

export type Dataset = {
  id: string;
  name: string;
  file_path: string;
  file_type: string;
  file_hash: string;
  rows_count: number;
  columns_count: number;
  columns_json: string;
  columns: string[];
  registered_at: string;
  note?: string | null;
  hash_status?: "new" | "consistent" | "changed";
  previous_dataset_id?: string;
};

export type DatasetRegisterPayload = {
  file_path: string;
  name?: string;
  note?: string;
};

export function registerDataset(payload: DatasetRegisterPayload) {
  return apiRequest<{ message: string; dataset: Dataset }>("/api/datasets/register", {
    method: "POST",
    body: JSON.stringify(payload)
  });
}

export function uploadDataset(file: File, payload: { name?: string; note?: string }) {
  const formData = new FormData();
  formData.append("file", file);
  if (payload.name) formData.append("name", payload.name);
  if (payload.note) formData.append("note", payload.note);

  return apiRequest<{ message: string; dataset: Dataset }>("/api/datasets/upload", {
    method: "POST",
    body: formData
  });
}

export function fetchDatasets() {
  return apiRequest<Dataset[]>("/api/datasets");
}

export function datasetDownloadUrl(datasetId: string) {
  return `/api/datasets/${encodeURIComponent(datasetId)}/download`;
}

export function downloadDataset(datasetId: string) {
  return downloadApiFile(datasetDownloadUrl(datasetId), `${datasetId}.dataset`);
}
