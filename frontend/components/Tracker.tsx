"use client";

import { useState } from "react";
import { STATUSES, type Application } from "@/lib/api";

const COLUMN_STYLE: Record<string, string> = {
  lead: "border-t-slate-400",
  applied: "border-t-sky-500",
  assessment: "border-t-amber-500",
  interview: "border-t-indigo-500",
  offer: "border-t-emerald-500",
  rejected: "border-t-rose-500",
};

const label = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);
const fmt = (d: string) => new Date(d).toLocaleDateString("en-AU", { day: "numeric", month: "short" });

function FollowupBadge({ app }: { app: Application }) {
  const s = app.followup_status ?? "none";
  if (s === "sent") return <Badge tone="emerald">✓ Followed up {app.followed_up_at ? fmt(app.followed_up_at) : ""}</Badge>;
  if (s === "drafted") return <Badge tone="indigo">✎ Follow-up draft ready</Badge>;
  if (s === "needs_contact") return <Badge tone="amber">Needs contact email</Badge>;
  if (s === "failed") return <Badge tone="rose">Follow-up failed</Badge>;
  if (app.followup_due_at) {
    const due = new Date(app.followup_due_at);
    return due <= new Date() ? (
      <Badge tone="amber">Follow-up due</Badge>
    ) : (
      <Badge tone="slate">Follow-up {fmt(app.followup_due_at)}</Badge>
    );
  }
  return null;
}

function Badge({ tone, children }: { tone: string; children: React.ReactNode }) {
  const tones: Record<string, string> = {
    emerald: "bg-emerald-100 text-emerald-700",
    indigo: "bg-indigo-100 text-indigo-700",
    amber: "bg-amber-100 text-amber-800",
    rose: "bg-rose-100 text-rose-700",
    slate: "bg-slate-100 text-slate-600",
  };
  return <span className={`inline-block rounded-full px-2 py-0.5 text-[11px] font-medium ${tones[tone]}`}>{children}</span>;
}

function AppCard({
  app,
  onStatusChange,
  onFollowUp,
  onContact,
  onDelete,
}: {
  app: Application;
  onStatusChange: (id: number, status: string) => void;
  onFollowUp: (id: number) => Promise<void>;
  onContact: (id: number, email: string) => Promise<void>;
  onDelete: (id: number) => void;
}) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [contact, setContact] = useState(app.contact_email ?? "");
  const canFollowUp = !["offer", "rejected"].includes(app.status);

  const followUp = async () => {
    setBusy(true);
    try {
      await onFollowUp(app.id);
    } finally {
      setBusy(false);
    }
  };

  return (
    <article className="rounded-lg border border-slate-100 bg-slate-50 p-2">
      <button onClick={() => setOpen(!open)} className="w-full text-left">
        <p className="text-sm font-medium">{app.company}</p>
        <p className="text-xs text-slate-500">{app.role}</p>
      </button>
      <div className="mt-1">
        <FollowupBadge app={app} />
      </div>
      <div className="mt-2 flex items-center justify-between gap-2">
        <span className="text-[11px] text-slate-400">{fmt(app.last_activity)}</span>
        <select
          aria-label={`Status for ${app.company}`}
          value={app.status}
          onChange={(e) => onStatusChange(app.id, e.target.value)}
          className="rounded border border-slate-200 bg-white px-1 py-0.5 text-[11px]"
        >
          {STATUSES.map((s) => (
            <option key={s} value={s}>
              {label(s)}
            </option>
          ))}
        </select>
      </div>

      {open && (
        <div className="mt-2 space-y-2 border-t border-slate-200 pt-2 text-xs">
          <div>
            <p className="text-slate-500">
              Contact{app.contact_source ? ` (${app.contact_source === "lookup" ? "found via lookup" : app.contact_source})` : ""}
            </p>
            <div className="mt-1 flex gap-1">
              <input
                value={contact}
                onChange={(e) => setContact(e.target.value)}
                placeholder="hr@company.com"
                className="min-w-0 flex-1 rounded border border-slate-200 bg-white px-1.5 py-1"
              />
              <button
                onClick={() => onContact(app.id, contact)}
                className="rounded border border-slate-200 bg-white px-2 hover:bg-slate-100"
              >
                Save
              </button>
            </div>
          </div>
          {app.followup_note && <p className="text-slate-600">{app.followup_note}</p>}
          {app.followup_text && (
            <details>
              <summary className="cursor-pointer text-indigo-600">View follow-up</summary>
              <pre className="mt-1 whitespace-pre-wrap font-sans text-slate-700">{app.followup_text}</pre>
            </details>
          )}
          {app.followup_status === "drafted" && (
            <a
              href="https://mail.google.com/mail/u/0/#drafts"
              target="_blank"
              rel="noreferrer"
              className="block font-medium text-indigo-600 hover:underline"
            >
              Review &amp; send in Gmail ↗
            </a>
          )}
          <div className="flex justify-between gap-2">
            {canFollowUp && (
              <button
                onClick={followUp}
                disabled={busy}
                className="rounded bg-indigo-600 px-2 py-1 font-medium text-white hover:bg-indigo-500 disabled:opacity-60"
              >
                {busy ? "Writing…" : "Follow up now"}
              </button>
            )}
            <button
              onClick={() => window.confirm(`Remove ${app.company} from the tracker?`) && onDelete(app.id)}
              className="text-slate-400 hover:text-rose-600"
            >
              Remove
            </button>
          </div>
        </div>
      )}
    </article>
  );
}

export default function Tracker({
  apps,
  onStatusChange,
  onFollowUp,
  onContact,
  onDelete,
}: {
  apps: Application[];
  onStatusChange: (id: number, status: string) => void;
  onFollowUp: (id: number) => Promise<void>;
  onContact: (id: number, email: string) => Promise<void>;
  onDelete: (id: number) => void;
}) {
  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
      {STATUSES.map((status) => {
        const items = apps.filter((a) => a.status === status);
        return (
          <section
            key={status}
            className={`rounded-xl border border-t-4 border-slate-200 bg-white p-3 shadow-sm ${COLUMN_STYLE[status]}`}
          >
            <header className="mb-2 flex items-center justify-between">
              <h3 className="text-sm font-semibold">{label(status)}</h3>
              <span className="rounded-full bg-slate-100 px-2 text-xs text-slate-600">{items.length}</span>
            </header>
            <div className="space-y-2">
              {items.length === 0 && <p className="text-xs text-slate-400">Nothing here yet</p>}
              {items.map((a) => (
                <AppCard
                  key={a.id}
                  app={a}
                  onStatusChange={onStatusChange}
                  onFollowUp={onFollowUp}
                  onContact={onContact}
                  onDelete={onDelete}
                />
              ))}
            </div>
          </section>
        );
      })}
    </div>
  );
}
