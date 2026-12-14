"use client";

import { useState } from "react";
import type { Settings, SettingsPatch as Patch } from "@/lib/api";
import ExtensionPanel from "@/components/ExtensionPanel";

export default function SettingsPanel({
  settings,
  onSave,
  onUpload,
  onRecheck,
  onDeleteAccount,
}: {
  settings: Settings;
  onSave: (patch: Patch) => Promise<void>;
  onUpload: (file: File) => Promise<void>;
  onRecheck: () => Promise<void>;
  onDeleteAccount: () => void;
}) {
  const [name, setName] = useState(settings.name ?? "");
  const [days, setDays] = useState(settings.followup_days);
  const [aboutMe, setAboutMe] = useState(settings.about_me ?? "");
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);

  const save = async () => {
    setBusy(true);
    setSaved(false);
    try {
      await onSave({ name: name.trim() || undefined, followup_days: days, about_me: aboutMe });
      setSaved(true);
    } finally {
      setBusy(false);
    }
  };

  const toggleAutoSend = async (on: boolean) => {
    if (
      on &&
      !window.confirm(
        "Turn on auto-send?\n\nFollow-ups will be emailed to companies automatically without you reviewing them first. You can turn this off any time.",
      )
    )
      return;
    await onSave({ followup_auto_send: on });
  };

  return (
    <section className="grid gap-4 rounded-2xl border border-slate-200/80 bg-white/80 p-5 shadow-sm backdrop-blur lg:grid-cols-2">
      <div className="space-y-3">
        <h3 className="font-semibold">Profile</h3>
        <label className="block text-sm">
          <span className="text-slate-600">Full name (used to sign emails)</span>
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2"
          />
        </label>
        <label className="block text-sm">
          <span className="text-slate-600">About me (optional, helps the cover letters)</span>
          <textarea
            value={aboutMe}
            onChange={(e) => setAboutMe(e.target.value)}
            maxLength={1500}
            rows={3}
            placeholder="e.g. 3rd year Computing Science at UTS, Dean's List, interested in security and automation…"
            className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2"
          />
        </label>
        <div className="text-sm">
          <p className="text-slate-600">Resume (PDF, attached to follow-ups sent to careers/HR inboxes)</p>
          <div className="mt-1 flex flex-wrap items-center gap-3">
            <span className={settings.has_resume ? "text-emerald-700" : "text-amber-700"}>
              {settings.has_resume ? `✓ ${settings.resume_filename ?? "resume.pdf"}` : "No resume uploaded"}
            </span>
            <label className="cursor-pointer rounded-lg border border-slate-200 px-3 py-1.5 hover:bg-slate-50">
              {settings.has_resume ? "Replace" : "Upload PDF"}
              <input
                type="file"
                accept="application/pdf"
                className="hidden"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) onUpload(f);
                  e.target.value = "";
                }}
              />
            </label>
          </div>
        </div>
      </div>

      <div className="space-y-3">
        <h3 className="font-semibold">Follow-ups</h3>
        <label className="block text-sm">
          <span className="text-slate-600">Follow up after this many days with no reply</span>
          <input
            type="number"
            min={1}
            max={60}
            value={days}
            onChange={(e) => setDays(Number(e.target.value))}
            className="mt-1 w-24 rounded-lg border border-slate-200 px-3 py-2"
          />
        </label>
        <label className="flex items-start gap-3 text-sm">
          <input
            type="checkbox"
            checked={settings.followup_auto_send}
            onChange={(e) => toggleAutoSend(e.target.checked)}
            className="mt-1"
          />
          <span>
            <span className="font-medium">Auto-send follow-ups</span>
            <span className="block text-slate-500">
              Off: follow-ups are saved as Gmail drafts for you to check. On: they&apos;re sent automatically.
            </span>
          </span>
        </label>
        <div className="text-sm">
          <p className="text-slate-600">Follow up on applications from:</p>
          <div className="mt-1 flex flex-wrap gap-2">
            {Object.entries(settings.sources).map(([key, name]) => {
              const on = !settings.followup_off_sources.includes(key);
              return (
                <button
                  key={key}
                  type="button"
                  onClick={() =>
                    onSave({
                      followup_off_sources: on
                        ? [...settings.followup_off_sources, key]
                        : settings.followup_off_sources.filter((s) => s !== key),
                    })
                  }
                  className={`rounded-full border px-3 py-1 text-xs font-medium ${
                    on ? "border-indigo-200 bg-indigo-50 text-indigo-700" : "border-slate-200 bg-white text-slate-400 line-through"
                  }`}
                >
                  {name}
                </button>
              );
            })}
          </div>
          <p className="mt-1 text-xs text-slate-500">
            Tap to switch off. Job-board applications (e.g. Seek) often can&apos;t be followed up with the employer directly.
          </p>
        </div>
        <ul className="space-y-1 text-sm text-slate-600">
          <li>
            {settings.contact_lookup_enabled ? "✓" : "✗"} Company email lookup{" "}
            {settings.contact_lookup_enabled ? "(Hunter.io)" : "(add HUNTER_API_KEY to backend/.env)"}
          </li>
          <li>
            {settings.scheduler_enabled ? "✓" : "✗"} Background check{" "}
            {settings.scheduler_enabled ? `every ${settings.scheduler_interval_minutes} min` : "(disabled)"}
          </li>
        </ul>
      </div>

      <AiPanel settings={settings} onSave={onSave} onRecheck={onRecheck} />

      <div className="border-t border-slate-200/80 pt-5 lg:col-span-2">
        <ExtensionPanel />
      </div>

      <div className="flex items-center gap-3 lg:col-span-2">
        <button
          onClick={save}
          disabled={busy}
          className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700 disabled:opacity-60"
        >
          {busy ? "Saving…" : "Save settings"}
        </button>
        {saved && <span className="text-sm text-emerald-700">Saved</span>}
        <button onClick={onDeleteAccount} className="ml-auto text-sm text-slate-400 hover:text-rose-600">
          Delete account
        </button>
      </div>
    </section>
  );
}

const PURPOSE_LABELS: Record<string, string> = {
  classify: "Sorting emails",
  followup: "Follow-ups",
  cover_letter: "Cover letters",
  reply: "Reply drafts",
  other: "Other",
};

const compact = (n: number) =>
  n >= 1_000_000 ? `${(n / 1_000_000).toFixed(1)}M` : n >= 1000 ? `${Math.round(n / 1000)}k` : String(n);

function AiPanel({
  settings,
  onSave,
  onRecheck,
}: {
  settings: Settings;
  onSave: (patch: Patch) => Promise<void>;
  onRecheck: () => Promise<void>;
}) {
  const [busy, setBusy] = useState(false);
  const u = settings.ai_usage;
  const total = u.input_tokens + u.output_tokens;
  const parts = Object.entries(u.by_purpose).sort((a, b) => b[1].input_tokens - a[1].input_tokens);
  const month = new Date(u.since).toLocaleDateString("en-AU", { month: "long" });

  return (
    <div className="grid gap-4 border-t border-slate-100 pt-4 lg:col-span-2 lg:grid-cols-2">
      <div className="space-y-3">
        <h3 className="font-semibold">Email scanning</h3>
        <label className="flex items-start gap-3 text-sm">
          <input
            type="checkbox"
            checked={settings.prefilter_enabled}
            onChange={(e) => onSave({ prefilter_enabled: e.target.checked })}
            className="mt-1"
          />
          <span>
            <span className="font-medium">Free pre-filter</span>
            <span className="block text-slate-500">
              Skips receipts, login codes, newsletters and social notifications without using the AI. Anything that
              mentions jobs, comes from a job site or hiring platform, or replies to an application always gets checked.
            </span>
          </span>
        </label>
        <button
          onClick={async () => {
            setBusy(true);
            try {
              await onRecheck();
            } finally {
              setBusy(false);
            }
          }}
          disabled={busy}
          className="text-sm text-indigo-600 hover:underline disabled:opacity-60"
        >
          {busy ? "Working…" : "Re-check skipped emails on the next sync"}
        </button>
      </div>

      <div className="space-y-2 text-sm">
        <h3 className="font-semibold">AI usage in {month}</h3>
        {u.calls === 0 ? (
          <p className="text-slate-500">No AI calls yet this month.</p>
        ) : (
          <>
            <p>
              <span className="text-2xl font-semibold">{compact(total)}</span>{" "}
              <span className="text-slate-500">
                tokens · {u.calls} call{u.calls === 1 ? "" : "s"}
                {u.estimated_cost_usd !== undefined ? ` · ≈ US$${u.estimated_cost_usd.toFixed(2)}` : ""}
              </span>
            </p>
            <ul className="space-y-1">
              {parts.map(([purpose, v]) => {
                const t = v.input_tokens + v.output_tokens;
                return (
                  <li key={purpose} className="flex items-center gap-2 text-xs">
                    <span className="w-28 shrink-0 text-slate-500">{PURPOSE_LABELS[purpose] ?? purpose}</span>
                    <span className="h-2 flex-1 rounded-full bg-slate-100">
                      <span
                        className="block h-2 rounded-full bg-indigo-500"
                        style={{ width: `${Math.max(2, (t / total) * 100)}%` }}
                      />
                    </span>
                    <span className="w-24 shrink-0 text-right tabular-nums text-slate-600">
                      {compact(t)} · {v.calls}×
                    </span>
                  </li>
                );
              })}
            </ul>
            {u.estimated_cost_usd === undefined && (
              <p className="text-xs text-slate-400">
                Add LLM_PRICE_INPUT_PER_M / LLM_PRICE_OUTPUT_PER_M to backend/.env to see an estimated cost.
              </p>
            )}
          </>
        )}
      </div>
    </div>
  );
}
