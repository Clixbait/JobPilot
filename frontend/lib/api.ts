export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type User = {
  id: number;
  email: string;
  name: string | null;
  gmail_needs_reconnect: boolean;
  is_demo: boolean;
};

export type JobStatus<T> = {
  kind: string;
  status: "idle" | "running" | "done" | "error";
  result?: T;
  error?: string | null;
};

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

export type ApiToken = {
  id: number;
  name: string;
  prefix: string;
  created_at: string;
  last_used_at: string | null;
};

export type Application = {
  id: number;
  company: string;
  role: string;
  status: string;
  source: string | null;
  last_activity: string;
  created_at: string;
  contact_email: string | null;
  contact_source: string | null;
  job_description: string | null;
  job_url: string | null;
  location: string | null;
  followup_status: string | null;
  followup_count: number | null;
  followed_up_at: string | null;
  followup_to: string | null;
  followup_text: string | null;
  followup_note: string | null;
  followup_due_at: string | null;
  followups_enabled: boolean;
};

export type Settings = {
  name: string | null;
  email: string;
  followup_days: number;
  followup_auto_send: boolean;
  about_me: string | null;
  has_resume: boolean;
  resume_filename: string | null;
  contact_lookup_enabled: boolean;
  scheduler_enabled: boolean;
  scheduler_interval_minutes: number;
  followup_off_sources: string[];
  sources: Record<string, string>;
  prefilter_enabled: boolean;
  ai_usage: AiUsage;
};

export type FollowupRun = {
  due: number;
  drafted: number;
  sent: number;
  needs_contact: number;
  failed: number;
  details: string[];
};

export type NewApplication = {
  company: string;
  role: string;
  applied_on?: string;
  source: string;
  contact_email?: string;
  job_description?: string;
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
  skipped: number;
  ai_checked: number;
};

export type AiUsage = {
  since: string;
  calls: number;
  input_tokens: number;
  output_tokens: number;
  by_purpose: Record<string, { calls: number; input_tokens: number; output_tokens: number }>;
  estimated_cost_usd?: number;
};

export type AgendaItem = {
  key: string;
  kind: "interview" | "assessment" | "deadline" | "other" | "followup" | "followup_batch" | "send_draft";
  title: string;
  company: string | null;
  application_id: number | null;
  event_id: number | null;
  starts_at: string;
  all_day: boolean;
  overdue: boolean;
  calendar_url: string | null;
};

export type NewEvent = { title: string; kind: string; start: string; application_id?: number };

export type Insights = {
  total: number;
  weekly: { week_start: string; count: number }[];
  funnel: { stage: string; count: number }[];
  by_source: {
    source: string;
    label: string;
    applications: number;
    responses: number;
    interviews: number;
    response_rate: number | null;
  }[];
  followup_effect: Record<
    "with_followup" | "without_followup",
    { applications: number; responses: number; response_rate: number | null }
  >;
  reply_time: { median_days: number | null; sample: number };
};

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const isForm = init.body instanceof FormData;
  const res = await fetch(`${API_URL}${path}`, {
    ...init,
    credentials: "include", // send the session cookie
    // Let the browser set the multipart boundary for file uploads.
    headers: isForm ? init.headers : { "Content-Type": "application/json", ...(init.headers ?? {}) },
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail ?? detail);
    } catch {}
    if (res.status === 403 && detail === "demo") {
      detail = "That needs a real Gmail account, so it's switched off in the demo.";
    }
    throw new ApiError(res.status, detail);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

/** Start a background job and wait for it to finish (slow work runs server-side
 *  in the background so it never hits proxy timeouts). */
async function runJob<T>(startPath: string, kind: string): Promise<T> {
  await request(startPath, { method: "POST" });
  for (let delay = 800; ; delay = Math.min(delay * 1.3, 3000)) {
    await sleep(delay);
    const job = await request<JobStatus<T>>(`/jobs/${kind}`);
    if (job.status === "done") return job.result as T;
    if (job.status === "error") {
      throw new ApiError(job.error === "gmail_reconnect" ? 409 : 500, job.error ?? "Something went wrong");
    }
  }
}

export const api = {
  loginUrl: `${API_URL}/auth/google/login`,
  me: () => request<User>("/auth/me"),
  setName: (name: string) => request<User>("/auth/me", { method: "PATCH", body: JSON.stringify({ name }) }),
  logout: () => request<{ ok: boolean }>("/auth/logout", { method: "POST" }),
  startDemo: () => request<{ ok: boolean }>("/auth/demo", { method: "POST" }),
  sync: () => runJob<SyncResult>("/emails/sync", "sync"),
  emails: () => request<Email[]>("/emails"),
  draft: (id: number, instructions?: string) =>
    request<Email>(`/emails/${id}/draft`, { method: "POST", body: JSON.stringify({ instructions }) }),
  applications: () => request<Application[]>("/applications"),
  setStatus: (id: number, status: string) =>
    request<Application>(`/applications/${id}`, { method: "PATCH", body: JSON.stringify({ status }) }),
  updateApplication: (
    id: number,
    patch: { contact_email?: string; job_description?: string; source?: string; status?: string },
  ) =>
    request<Application>(`/applications/${id}`, { method: "PATCH", body: JSON.stringify(patch) }),
  addApplication: (app: NewApplication) =>
    request<Application>("/applications", { method: "POST", body: JSON.stringify(app) }),
  deleteApplication: (id: number) => request<void>(`/applications/${id}`, { method: "DELETE" }),
  followUpNow: (id: number) => request<Application>(`/applications/${id}/follow-up`, { method: "POST" }),
  runFollowups: () => runJob<FollowupRun>("/follow-ups/run", "followups"),
  checkFollowups: () => request<{ moved: number }>("/follow-ups/check", { method: "POST" }),
  upcoming: () => request<AgendaItem[]>("/upcoming"),
  addEvent: (e: NewEvent) => request<{ id: number }>("/upcoming/events", { method: "POST", body: JSON.stringify(e) }),
  setEventDone: (id: number, done = true) =>
    request<{ ok: boolean }>(`/upcoming/events/${id}`, { method: "PATCH", body: JSON.stringify({ done }) }),
  rescanDates: () => runJob<{ checked: number; found: number }>("/upcoming/rescan", "rescan"),
  deleteAccount: () => request<{ ok: boolean }>("/auth/me", { method: "DELETE" }),
  insights: () => request<Insights>("/insights"),
  recheckSkipped: () => request<{ removed: number }>("/settings/recheck-skipped", { method: "POST" }),
  listTokens: () => request<ApiToken[]>("/settings/extension-tokens"),
  createToken: (name: string) =>
    request<ApiToken & { token: string }>("/settings/extension-tokens", {
      method: "POST",
      body: JSON.stringify({ name }),
    }),
  revokeToken: (id: number) => request<void>(`/settings/extension-tokens/${id}`, { method: "DELETE" }),
  settings: () => request<Settings>("/settings"),
  updateSettings: (patch: SettingsPatch) =>
    request<Settings>("/settings", { method: "PATCH", body: JSON.stringify(patch) }),
  uploadResume: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<Settings>("/settings/resume", { method: "POST", body: form });
  },
  stats: () => request<Stats>("/stats"),
};

export type SettingsPatch = Partial<
  Pick<Settings, "name" | "followup_days" | "followup_auto_send" | "about_me" | "followup_off_sources" | "prefilter_enabled">
>;

export const STATUSES = ["lead", "applied", "followed_up", "assessment", "interview", "offer", "rejected"] as const;

export const STATUS_LABELS: Record<string, string> = {
  lead: "Lead",
  applied: "Applied",
  followed_up: "Followed up",
  assessment: "Assessment",
  interview: "Interview",
  offer: "Offer",
  rejected: "Rejected",
};

export const SOURCE_LABELS: Record<string, string> = {
  seek: "Seek",
  linkedin: "LinkedIn",
  indeed: "Indeed",
  gradconnection: "GradConnection",
  prosple: "Prosple",
  company: "Company site",
  other: "Other",
};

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
