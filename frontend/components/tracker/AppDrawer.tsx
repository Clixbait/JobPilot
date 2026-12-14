"use client";

import { motion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import { CATEGORY_LABELS, SOURCE_LABELS, STATUSES, type Application, type Email } from "@/lib/api";
import { FollowupBadge, STATUS_DOT, fmtDate, statusLabel } from "./meta";

export type DrawerHandlers = {
  onStatusChange: (id: number, status: string) => void;
  onUpdate: (id: number, patch: { contact_email?: string; job_description?: string; source?: string }) => Promise<void>;
  onFollowUp: (id: number) => Promise<void>;
  onDelete: (id: number) => void;
};

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="space-y-2 border-t border-slate-100 px-5 py-4">
      <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-400">{title}</h3>
      {children}
    </section>
  );
}

export default function AppDrawer({
  app,
  emails,
  onClose,
  handlers,
}: {
  app: Application;
  emails: Email[];
  onClose: () => void;
  handlers: DrawerHandlers;
}) {
  const [contact, setContact] = useState(app.contact_email ?? "");
  const [jd, setJd] = useState(app.job_description ?? "");
  const [busy, setBusy] = useState<string | null>(null);
  const closeRef = useRef<HTMLButtonElement>(null);

  // Reset the form when switching to another application.
  useEffect(() => {
    setContact(app.contact_email ?? "");
    setJd(app.job_description ?? "");
  }, [app.id, app.contact_email, app.job_description]);

  useEffect(() => {
    closeRef.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const act = async (key: string, fn: () => Promise<void>) => {
    setBusy(key);
    try {
      await fn();
    } finally {
      setBusy(null);
    }
  };

  const canFollowUp = !["offer", "rejected", "interview"].includes(app.status);
  const related = emails
    .filter((e) => e.application_id === app.id)
    .sort((a, b) => (b.received_at ?? "").localeCompare(a.received_at ?? ""));

  return (
    <div className="fixed inset-0 z-40" role="dialog" aria-modal="true" aria-label={`${app.company} details`}>
      <motion.div
        className="absolute inset-0 bg-slate-900/20 dark:bg-black/60"
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        exit={{ opacity: 0 }}
        onClick={onClose}
      />
      <motion.aside
        initial={{ x: "100%" }}
        animate={{ x: 0 }}
        exit={{ x: "100%" }}
        transition={{ type: "spring", stiffness: 380, damping: 38 }}
        className="absolute inset-y-0 right-0 flex w-full flex-col overflow-y-auto bg-white shadow-2xl sm:w-[440px] [scrollbar-width:thin]"
      >
        <header className="flex items-start justify-between gap-3 px-5 pb-3 pt-5">
          <div className="min-w-0">
            <h2 className="truncate text-lg font-bold">{app.company}</h2>
            <p className="text-sm text-slate-500">{app.role}</p>
            {(app.location || app.job_url) && (
              <p className="mt-1 flex flex-wrap items-center gap-x-3 text-xs text-slate-500">
                {app.location && <span>{app.location}</span>}
                {app.job_url && /^https?:\/\//.test(app.job_url) && (
                  <a
                    href={app.job_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="font-medium text-indigo-600 hover:underline"
                  >
                    View job ad ↗
                  </a>
                )}
              </p>
            )}
          </div>
          <button
            ref={closeRef}
            onClick={onClose}
            aria-label="Close"
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
          >
            <svg viewBox="0 0 20 20" className="h-5 w-5" fill="currentColor" aria-hidden>
              <path d="M5.3 5.3a1 1 0 0 1 1.4 0L10 8.6l3.3-3.3a1 1 0 1 1 1.4 1.4L11.4 10l3.3 3.3a1 1 0 0 1-1.4 1.4L10 11.4l-3.3 3.3a1 1 0 0 1-1.4-1.4L8.6 10 5.3 6.7a1 1 0 0 1 0-1.4Z" />
            </svg>
          </button>
        </header>

        <div className="grid grid-cols-2 gap-3 px-5 pb-4 text-sm">
          <label className="space-y-1">
            <span className="text-xs text-slate-500">Status</span>
            <div className="flex items-center gap-2 rounded-lg border border-slate-200 px-2">
              <span className={`h-2 w-2 rounded-full ${STATUS_DOT[app.status]}`} aria-hidden />
              <select
                value={app.status}
                onChange={(e) => handlers.onStatusChange(app.id, e.target.value)}
                className="w-full bg-transparent py-1.5"
              >
                {STATUSES.map((s) => (
                  <option key={s} value={s}>
                    {statusLabel(s)}
                  </option>
                ))}
              </select>
            </div>
          </label>
          <label className="space-y-1">
            <span className="text-xs text-slate-500">Applied through</span>
            <select
              value={app.source ?? "other"}
              onChange={(e) => handlers.onUpdate(app.id, { source: e.target.value })}
              className="w-full rounded-lg border border-slate-200 px-2 py-1.5"
            >
              {Object.entries(SOURCE_LABELS).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
          </label>
          <p className="col-span-2 text-xs text-slate-500">
            Last activity {fmtDate(app.last_activity)} · added {fmtDate(app.created_at)}
          </p>
        </div>

        <Section title="Follow-up">
          <FollowupBadge app={app} long />
          {app.followup_note && <p className="text-sm text-slate-600">{app.followup_note}</p>}
          {app.followup_text && (
            <details className="rounded-lg bg-slate-50 p-3 text-sm">
              <summary className="cursor-pointer font-medium text-indigo-600">View the email</summary>
              <pre className="mt-2 whitespace-pre-wrap font-sans text-slate-700">{app.followup_text}</pre>
            </details>
          )}
          <div className="flex flex-wrap items-center gap-3">
            {canFollowUp && (
              <button
                onClick={() => act("followup", () => handlers.onFollowUp(app.id))}
                disabled={busy !== null}
                className="rounded-lg bg-indigo-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-indigo-500 disabled:opacity-60"
              >
                {busy === "followup" ? "Writing…" : app.followup_count ? "Follow up again" : "Follow up now"}
              </button>
            )}
            {app.followup_status === "drafted" && (
              <a
                href="https://mail.google.com/mail/u/0/#drafts"
                target="_blank"
                rel="noreferrer"
                className="text-sm font-medium text-indigo-600 hover:underline"
              >
                Review &amp; send in Gmail ↗
              </a>
            )}
          </div>
        </Section>

        <Section title="Contact">
          <p className="text-xs text-slate-500">
            {app.contact_source === "thread"
              ? "From their email to you"
              : app.contact_source === "lookup"
                ? "Found via company lookup"
                : app.contact_source === "manual"
                  ? "Added by you"
                  : "No contact yet. Follow-ups will try to look one up."}
          </p>
          <div className="flex gap-2">
            <input
              type="email"
              value={contact}
              onChange={(e) => setContact(e.target.value)}
              placeholder="hr@company.com"
              className="min-w-0 flex-1 rounded-lg border border-slate-200 px-3 py-1.5 text-sm"
            />
            <button
              onClick={() => act("contact", () => handlers.onUpdate(app.id, { contact_email: contact }))}
              disabled={busy !== null || contact === (app.contact_email ?? "")}
              className="rounded-lg border border-slate-200 px-3 text-sm hover:bg-slate-50 disabled:opacity-50"
            >
              {busy === "contact" ? "Saving…" : "Save"}
            </button>
          </div>
        </Section>

        <Section title="Job description">
          <textarea
            value={jd}
            onChange={(e) => setJd(e.target.value)}
            rows={4}
            maxLength={15000}
            placeholder="Paste the ad here. It makes follow-ups and cover letters much more specific."
            className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
          />
          {jd !== (app.job_description ?? "") && (
            <button
              onClick={() => act("jd", () => handlers.onUpdate(app.id, { job_description: jd }))}
              disabled={busy !== null}
              className="rounded-lg border border-slate-200 px-3 py-1.5 text-sm hover:bg-slate-50"
            >
              {busy === "jd" ? "Saving…" : "Save description"}
            </button>
          )}
        </Section>

        <Section title={`Emails (${related.length})`}>
          {related.length === 0 && <p className="text-sm text-slate-400">No emails linked yet.</p>}
          <ul className="space-y-2">
            {related.map((e) => (
              <li key={e.id} className="rounded-lg border border-slate-100 p-2.5 text-sm">
                <div className="flex justify-between gap-2 text-xs text-slate-500">
                  <span>{CATEGORY_LABELS[e.category] ?? e.category}</span>
                  <span>{e.received_at ? fmtDate(e.received_at) : ""}</span>
                </div>
                <p className="mt-0.5 truncate font-medium">{e.subject || "(no subject)"}</p>
                {e.summary && <p className="text-xs text-slate-600">{e.summary}</p>}
              </li>
            ))}
          </ul>
        </Section>

        <div className="mt-auto border-t border-slate-100 px-5 py-4">
          <button
            onClick={() => {
              if (window.confirm(`Remove ${app.company} from the tracker?`)) {
                handlers.onDelete(app.id);
                onClose();
              }
            }}
            className="text-sm text-slate-400 hover:text-rose-600"
          >
            Remove application
          </button>
        </div>
      </motion.aside>
    </div>
  );
}
