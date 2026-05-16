import { apiRequest } from "./client";

export type CleanupScope = "databases" | "uploads" | "runs";

export type ManagedRun = {
  run_id: string;
  experiment_name: string;
  dataset_id: string;
  run_dir?: string | null;
  sources: string[];
  sources_text: string;
  imported_at?: string | null;
};

export type ManagedDataset = {
  data_id: string;
  dataset_name: string;
  file_path?: string | null;
  sources: string[];
  sources_text: string;
  created_at?: string | null;
  managed_file: boolean;
};

export type CleanupRequest = {
  scopes?: CleanupScope[];
  run_ids?: string[];
  data_ids?: string[];
};

export type CleanupPreviewItem = {
  kind: string;
  title: string;
  path?: string | null;
  note: string;
};

export type CleanupPreview = {
  mode: string;
  message: string;
  items: CleanupPreviewItem[];
  blocking_messages: string[];
};

export function fetchManagedRuns() {
  return apiRequest<ManagedRun[]>("/api/admin/managed-runs");
}

export function fetchManagedDatasets() {
  return apiRequest<ManagedDataset[]>("/api/admin/managed-datasets");
}

export function previewCleanup(payload: CleanupRequest) {
  return apiRequest<CleanupPreview>("/api/admin/reset-preview", {
    method: "POST",
    body: JSON.stringify(payload)
  });
}

export function submitCleanup(payload: CleanupRequest) {
  return apiRequest<{ message: string }>("/api/admin/reset", {
    method: "POST",
    body: JSON.stringify(payload)
  });
}
