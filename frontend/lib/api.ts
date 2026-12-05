export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type User = { id: number; email: string; name: string | null };

export type Email = {
  id: number;
  sender: string;
  subject: string;
  snippet: string;
  received_at: string | null;
  category: string;
  company: string | null;
  role: string | null;
  confidence: number;
  summary: string | null;
  suspicious: boolean;
  application_id: number | null;
  draft_text: string | null;
  gmail_draft_id: string | null;
};

export type Application = {
  id: number;
  company: string;
  role: string;
  status: string;
  last_activity: string;
  created_at: string;
};

export type Stats = {
  total_applications: number;
  by_status: Record<string, number>;
  response_rate: number;
  interview_rate: number;
};

export type SyncResult = {
  fetched: number;
  new: number;
  job_related: number;
  applications_touched: number;
};

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, {
    ...init,
    credentials: "include", // send the session cookie
    headers: { "Content-Type": "application/json", ...(init.headers ?? {}) },
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = (await res.json()).detail ?? detail;
    } catch {}
    throw new ApiError(res.status, detail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  loginUrl: `${API_URL}/auth/google/login`,
  me: () => request<User>("/auth/me"),
  setName: (name: string) => request<User>("/auth/me", { method: "PATCH", body: JSON.stringify({ name }) }),
  logout: () => request<{ ok: boolean }>("/auth/logout", { method: "POST" }),
  sync: () => request<SyncResult>("/emails/sync", { method: "POST" }),
  emails: () => request<Email[]>("/emails"),
  draft: (id: number, instructions?: string) =>
    request<Email>(`/emails/${id}/draft`, { method: "POST", body: JSON.stringify({ instructions }) }),
  applications: () => request<Application[]>("/applications"),
  setStatus: (id: number, status: string) =>
    request<Application>(`/applications/${id}`, { method: "PATCH", body: JSON.stringify({ status }) }),
  stats: () => request<Stats>("/stats"),
};

export const STATUSES = ["lead", "applied", "assessment", "interview", "offer", "rejected"] as const;

export const CATEGORY_LABELS: Record<string, string> = {
  application_confirmation: "Applied",
  assessment: "Assessment",
  interview: "Interview",
  offer: "Offer",
  rejection: "Rejection",
  recruiter_outreach: "Recruiter",
  other_job: "Job-related",
  not_job: "Not job",
};
