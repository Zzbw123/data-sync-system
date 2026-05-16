import { apiRequest } from "./client";

export type CompareResult = {
  message: string;
  experiment_ids: string[];
  data_consistent: boolean;
  dataset_ids: string[];
  metrics: Array<{
    metric_name: string;
    values: Record<string, string | number | boolean | null>;
    numeric_delta: number | null;
  }>;
  warnings: string[];
};

export function compareExperiments(experiment_ids: string[]) {
  return apiRequest<CompareResult>("/api/compare", {
    method: "POST",
    body: JSON.stringify({ experiment_ids })
  });
}

