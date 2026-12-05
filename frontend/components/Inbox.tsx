"use client";

import { useState } from "react";
import { CATEGORY_LABELS, type Email } from "@/lib/api";

const BADGE: Record<string, string> = {
  interview: "bg-indigo-100 text-indigo-700",
  assessment: "bg-amber-100 text-amber-700",
  offer: "bg-emerald-100 text-emerald-700",
  rejection: "bg-rose-100 text-rose-700",
  recruiter_outreach: "bg-violet-100 text-violet-700",
  application_confirmation: "bg-sky-100 text-sky-700",
};

const DRAFTABLE = new Set([
  "interview",
  "assessment",
  "offer",
  "rejection",
  "recruiter_outreach",
  "application_confirmation",
]);

function EmailRow({ email, onDraft }: { email: Email; onDraft: (id: number, instructions: string) => Promise<void> }) {
  const [open, setOpen] = useState(false);
  const [instructions, setInstructions] = useState("");
  const [busy, setBusy] = useState(false);

  const draft = async () => {
    setBusy(true);
    try {
      await onDraft(email.id, instructions);
    } finally {
      setBusy(false);
    }
  };

  return (
    <li className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${BADGE[email.category] ?? "bg-slate-100 text-slate-600"}`}>
              {CATEGORY_LABELS[email.category] ?? email.category}
            </span>
            {email.suspicious && (
              <span
                className="rounded-full bg-red-100 px-2 py-0.5 text-xs font-medium text-red-700"
                title="This email contains text that looks like it's trying to manipulate an AI. Treat links and requests in it with care."
              >
                ⚠ Suspicious
              </span>
            )}
            {email.company && <span className="text-sm font-medium">{email.company}</span>}
            {email.role && <span className="text-sm text-slate-500">· {email.role}</span>}
          </div>
          <p className="mt-1 truncate font-medium">{email.subject || "(no subject)"}</p>
          <p className="truncate text-sm text-slate-500">{email.sender}</p>
          {email.summary && <p className="mt-1 text-sm text-slate-700">{email.summary}</p>}
        </div>
        <span className="text-xs text-slate-400">
          {email.received_at ? new Date(email.received_at).toLocaleDateString("en-AU") : ""}
        </span>
      </div>

      {DRAFTABLE.has(email.category) && (
        <div className="mt-3">
          {!open && !email.draft_text && (
            <button onClick={() => setOpen(true)} className="text-sm font-medium text-indigo-600 hover:underline">
              Draft a reply →
            </button>
          )}
          {open && !email.draft_text && (
            <div className="flex flex-col gap-2 sm:flex-row">
              <input
                value={instructions}
                onChange={(e) => setInstructions(e.target.value)}
                maxLength={300}
                placeholder="Optional: e.g. 'I'm free Tues/Thurs afternoons'"
                className="flex-1 rounded-lg border border-slate-200 px-3 py-2 text-sm"
              />
              <button
                onClick={draft}
                disabled={busy}
                className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-500 disabled:opacity-60"
              >
                {busy ? "Writing…" : "Create draft"}
              </button>
            </div>
          )}
          {email.draft_text && (
            <div className="rounded-lg bg-slate-50 p-3">
              <p className="mb-1 text-xs font-medium text-slate-500">Draft saved to Gmail (not sent)</p>
              <pre className="whitespace-pre-wrap font-sans text-sm text-slate-800">{email.draft_text}</pre>
              <a
                href="https://mail.google.com/mail/u/0/#drafts"
                target="_blank"
                rel="noreferrer"
                className="mt-2 inline-block text-sm font-medium text-indigo-600 hover:underline"
              >
                Review &amp; send in Gmail ↗
              </a>
            </div>
          )}
        </div>
      )}
    </li>
  );
}

export default function Inbox({
  emails,
  onDraft,
}: {
  emails: Email[];
  onDraft: (id: number, instructions: string) => Promise<void>;
}) {
  if (emails.length === 0) {
    return (
      <p className="rounded-xl border border-dashed border-slate-300 bg-white p-6 text-center text-sm text-slate-500">
        No job emails yet. Hit <strong>Sync inbox</strong> to scan your recent emails.
      </p>
    );
  }
  return (
    <ul className="space-y-3">
      {emails.map((e) => (
        <EmailRow key={e.id} email={e} onDraft={onDraft} />
      ))}
    </ul>
  );
}
