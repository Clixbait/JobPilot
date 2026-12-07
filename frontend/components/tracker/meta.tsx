import { SOURCE_LABELS, STATUS_LABELS, type Application } from "@/lib/api";

export const COLUMN_ACCENT: Record<string, string> = {
  lead: "border-t-slate-400",
  applied: "border-t-sky-500",
  followed_up: "border-t-cyan-500",
  assessment: "border-t-amber-500",
  interview: "border-t-indigo-500",
  offer: "border-t-emerald-500",
  rejected: "border-t-rose-500",
};

export const STATUS_DOT: Record<string, string> = {
  lead: "bg-slate-400",
  applied: "bg-sky-500",
  followed_up: "bg-cyan-500",
  assessment: "bg-amber-500",
  interview: "bg-indigo-500",
  offer: "bg-emerald-500",
  rejected: "bg-rose-500",
};

export const SOURCE_STYLE: Record<string, string> = {
  seek: "bg-pink-100 text-pink-700",
  linkedin: "bg-blue-100 text-blue-700",
  indeed: "bg-violet-100 text-violet-700",
  gradconnection: "bg-teal-100 text-teal-700",
  prosple: "bg-orange-100 text-orange-700",
  company: "bg-slate-200 text-slate-700",
  other: "bg-slate-100 text-slate-500",
};

export const statusLabel = (s: string) => STATUS_LABELS[s] ?? s;
export const sourceLabel = (s: string | null) => SOURCE_LABELS[s ?? "other"] ?? "Other";
export const fmtDate = (d: string) => new Date(d).toLocaleDateString("en-AU", { day: "numeric", month: "short" });

/** "today", "3d", "2w", "4mo" */
export function ago(d: string): string {
  const days = Math.floor((Date.now() - new Date(d).getTime()) / 86_400_000);
  if (days <= 0) return "today";
  if (days < 14) return `${days}d`;
  if (days < 60) return `${Math.floor(days / 7)}w`;
  return `${Math.floor(days / 30)}mo`;
}

export function SourceTag({ source, small = false }: { source: string | null; small?: boolean }) {
  return (
    <span
      className={`inline-block rounded-full font-medium ${small ? "px-1.5 py-px text-[10px]" : "px-2 py-0.5 text-[11px]"} ${
        SOURCE_STYLE[source ?? "other"] ?? SOURCE_STYLE.other
      }`}
    >
      {sourceLabel(source)}
    </span>
  );
}

type Tone = "emerald" | "indigo" | "amber" | "rose" | "slate";
const TONES: Record<Tone, string> = {
  emerald: "bg-emerald-100 text-emerald-700",
  indigo: "bg-indigo-100 text-indigo-700",
  amber: "bg-amber-100 text-amber-800",
  rose: "bg-rose-100 text-rose-700",
  slate: "bg-slate-100 text-slate-600",
};

/** Follow-up state as [tone, short label, long label], or null if nothing to show. */
export function followupInfo(app: Application): [Tone, string, string] | null {
  const s = app.followup_status ?? "none";
  const on = app.followed_up_at ? fmtDate(app.followed_up_at) : "";
  if (s === "sent") return ["emerald", `✓ ${on}`, `Followed up ${on}`];
  if (s === "drafted") return ["indigo", "✎ Draft", "Follow-up draft ready in Gmail"];
  if (s === "needs_contact") return ["amber", "No contact", "Needs a contact email"];
  if (s === "failed") return ["rose", "Failed", "Follow-up failed"];
  if (s === "discarded") return ["slate", "Deleted", "Follow-up draft was deleted"];
  if (!app.followups_enabled && app.status === "applied") return ["slate", "Manual", `No auto follow-up (${sourceLabel(app.source)})`];
  if (app.followup_due_at) {
    const due = new Date(app.followup_due_at);
    return due <= new Date()
      ? ["amber", "Due", "Follow-up due"]
      : ["slate", `⏱ ${fmtDate(app.followup_due_at)}`, `Follow-up on ${fmtDate(app.followup_due_at)}`];
  }
  return null;
}

export function FollowupBadge({ app, long = false }: { app: Application; long?: boolean }) {
  const info = followupInfo(app);
  if (!info) return null;
  const [tone, short, full] = info;
  return (
    <span
      title={full}
      className={`inline-block rounded-full font-medium ${long ? "px-2 py-0.5 text-[11px]" : "px-1.5 py-px text-[10px]"} ${TONES[tone]}`}
    >
      {long ? full : short}
    </span>
  );
}
