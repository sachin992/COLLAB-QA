export const API_BASE = import.meta.env.VITE_API_BASE || "http://localhost:8102";
export const MCP_GITHUB_URL = import.meta.env.VITE_GITHUB_MCP_URL || "http://localhost:3333/mcp";

export type ApiDocument = {
  doc_id: string;
  filename: string;
  path: string;
  version?: number | null;
  source_type?: string | null;
  content_hash?: string | null;
  visibility_scope?: string | null;
  owner_role?: string | null;
  deduplicated?: boolean | null;
};

export type AdminUser = {
  email: string;
  role: "user" | "admin";
  created_at?: string | null;
};

export type AuthResponse = {
  access_token: string;
  token_type: string;
  user_id: string;
  role: "user" | "admin";
};

export type SignupResponse = {
  message: string;
  user_id: string;
  role: "user" | "admin";
};

export type UserProfile = {
  user_id: string;
  role: "user" | "admin";
};

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers || {}),
    },
  });

  if (!response.ok) {
    const text = await response.text();
    throw new Error(text || `HTTP ${response.status}`);
  }

  return response.json() as Promise<T>;
}

export async function fetchMcpTools(): Promise<Record<string, string[]>> {
  const payload = await apiFetch<{ servers: Record<string, string[]> }>("/mcp/tools");
  return payload.servers;
}

export async function fetchGithubProfileSummaryViaBackend(input: {
  sessionId: string;
  userId: string;
  githubUrl: string;
}): Promise<{ summary: string; profile_data: Record<string, unknown> }> {
  return apiFetch<{ summary: string; profile_data: Record<string, unknown> }>("/mcp/github/profile-summary", {
    method: "POST",
    body: JSON.stringify({
      session_id: input.sessionId,
      user_id: input.userId,
      github_url: input.githubUrl,
    }),
  });
}

export async function fetchDocuments(userId: string): Promise<ApiDocument[]> {
  return apiFetch<ApiDocument[]>(`/documents?user_id=${encodeURIComponent(userId)}`);
}

export async function deleteDocument(userId: string, docId: string): Promise<{ deleted: boolean; doc_id: string }> {
  return apiFetch<{ deleted: boolean; doc_id: string }>(
    `/documents/${encodeURIComponent(docId)}?user_id=${encodeURIComponent(userId)}`,
    {
      method: "DELETE",
    },
  );
}

export async function uploadDocument(userId: string, file: File, targetScope: "kb_global" = "kb_global") {
  const form = new FormData();
  form.append("file", file);
  const response = await fetch(
    `${API_BASE}/documents/upload?user_id=${encodeURIComponent(userId)}&target_scope=${encodeURIComponent(targetScope)}`,
    {
      method: "POST",
      body: form,
    },
  );
  if (!response.ok) {
    const text = await response.text();
    throw new Error(text || `HTTP ${response.status}`);
  }
  return (await response.json()) as ApiDocument;
}

export async function uploadDocumentsBulk(
  userId: string,
  files: File[],
  targetScope: "kb_global" = "kb_global",
): Promise<{ count: number; documents: ApiDocument[] }> {
  const form = new FormData();
  for (const file of files) {
    form.append("files", file);
  }
  const response = await fetch(
    `${API_BASE}/documents/upload-bulk?user_id=${encodeURIComponent(userId)}&target_scope=${encodeURIComponent(targetScope)}`,
    {
      method: "POST",
      body: form,
    },
  );
  if (!response.ok) {
    const text = await response.text();
    throw new Error(text || `HTTP ${response.status}`);
  }
  return (await response.json()) as { count: number; documents: ApiDocument[] };
}

export async function bulkDeleteDocuments(userId: string, docIds: string[]) {
  return apiFetch<{ deleted_count: number; deleted_doc_ids: string[]; denied_doc_ids: string[] }>("/documents/bulk-delete", {
    method: "POST",
    body: JSON.stringify({ user_id: userId, doc_ids: docIds }),
  });
}

export async function fetchUserProfile(userId: string): Promise<UserProfile> {
  return apiFetch<UserProfile>(`/auth/me?user_id=${encodeURIComponent(userId)}`);
}

export async function fetchAdminKbDocuments(actingUserId: string): Promise<ApiDocument[]> {
  return apiFetch<ApiDocument[]>(`/documents/kb?user_id=${encodeURIComponent(actingUserId)}`);
}

export async function fetchAdminUsers(actingUserId: string): Promise<AdminUser[]> {
  return apiFetch<AdminUser[]>(`/documents/users?acting_user_id=${encodeURIComponent(actingUserId)}`);
}

export async function offboardUser(actingUserId: string, userId: string): Promise<{ offboarded: boolean }> {
  return apiFetch<{ offboarded: boolean }>(
    `/documents/users/${encodeURIComponent(userId)}?acting_user_id=${encodeURIComponent(actingUserId)}`,
    { method: "DELETE" },
  );
}
