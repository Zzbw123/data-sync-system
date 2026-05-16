import { apiRequest, clearAccessToken, setAccessToken } from "./client";

export type AuthUser = {
  id: string;
  username: string;
  email: string;
  is_admin: boolean;
  created_at: string;
  project_roles: Record<string, "owner" | "editor" | "viewer">;
};

export type LoginResponse = {
  access_token: string;
  token_type: "bearer";
  user: AuthUser;
};

export async function login(username: string, password: string) {
  const result = await apiRequest<LoginResponse>("/api/auth/login", {
    method: "POST",
    body: JSON.stringify({ username, password })
  });
  setAccessToken(result.access_token);
  return result;
}

export function fetchCurrentUser() {
  return apiRequest<AuthUser>("/api/auth/me");
}

export async function logout() {
  try {
    await apiRequest<{ message: string }>("/api/auth/logout", { method: "POST" });
  } finally {
    clearAccessToken();
  }
}
