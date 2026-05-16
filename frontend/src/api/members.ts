import { apiRequest } from "./client";

export type ProjectRole = "owner" | "editor" | "viewer";

export type Member = {
  id: string;
  username: string;
  email: string;
  is_admin: boolean;
  created_at: string;
  role: ProjectRole | null;
};

export type MemberPayload = {
  username: string;
  email: string;
  password?: string;
  role: ProjectRole;
  is_admin?: boolean;
};

export function fetchMembers() {
  return apiRequest<Member[]>("/api/members");
}

export function saveMember(payload: MemberPayload) {
  return apiRequest<{ message: string; user: Member }>("/api/members", {
    method: "POST",
    body: JSON.stringify(payload)
  });
}
