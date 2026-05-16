export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL;
export const AUTH_REQUIRED = import.meta.env.VITE_AUTH_REQUIRED === "true";
export const CHARTS_ENABLED = import.meta.env.VITE_CHARTS_ENABLED !== "false";
const TOKEN_STORAGE_KEY = "mcm_access_token";

if (!API_BASE_URL) {
  throw new Error("VITE_API_BASE_URL is not configured. Please set it in frontend/.env.development.");
}

export type ApiError = {
  message: string;
};

export function getAccessToken() {
  return localStorage.getItem(TOKEN_STORAGE_KEY);
}

export function setAccessToken(token: string) {
  localStorage.setItem(TOKEN_STORAGE_KEY, token);
}

export function clearAccessToken() {
  localStorage.removeItem(TOKEN_STORAGE_KEY);
}

function buildHeaders(headers: HeadersInit | undefined, isFormData: boolean) {
  const resolvedHeaders = new Headers(headers);
  const token = getAccessToken();
  if (token) {
    resolvedHeaders.set("Authorization", `Bearer ${token}`);
  }
  if (!isFormData && !resolvedHeaders.has("Content-Type")) {
    resolvedHeaders.set("Content-Type", "application/json");
  }
  return resolvedHeaders;
}

function formatFastApiDetail(detail: unknown) {
  if (typeof detail === "string") {
    return detail;
  }
  if (!Array.isArray(detail)) {
    return null;
  }
  const messages = detail
    .map((item) => {
      if (!item || typeof item !== "object") {
        return null;
      }
      const record = item as { loc?: unknown[]; msg?: unknown };
      const field = Array.isArray(record.loc) ? String(record.loc[record.loc.length - 1] ?? "") : "";
      const msg = typeof record.msg === "string" ? record.msg : "输入不符合要求";
      if (field === "password") {
        return "密码至少需要 8 位。";
      }
      return field ? `${field}: ${msg}` : msg;
    })
    .filter(Boolean);
  return messages.length > 0 ? messages.join("；") : null;
}

export async function apiRequest<T>(path: string, options: RequestInit = {}): Promise<T> {
  const isFormData = options.body instanceof FormData;
  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: buildHeaders(options.headers, isFormData),
    ...options
  });

  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    if (response.status === 401) {
      clearAccessToken();
      window.dispatchEvent(new CustomEvent("auth:unauthorized"));
    }
    const message =
      typeof payload.message === "string"
        ? payload.message
        : formatFastApiDetail(payload.detail) ?? "请求失败，请检查后端状态。";
    throw new Error(message);
  }
  return payload as T;
}

export async function downloadApiFile(path: string, filename: string) {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: buildHeaders(undefined, true)
  });
  if (!response.ok) {
    if (response.status === 401) {
      clearAccessToken();
      window.dispatchEvent(new CustomEvent("auth:unauthorized"));
    }
    throw new Error("文件下载失败，请检查权限或后端状态。");
  }
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
