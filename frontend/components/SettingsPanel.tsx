"use client";

import { useState } from "react";
import type { Settings, SettingsPatch as Patch } from "@/lib/api";

export default function SettingsPanel({
  settings,
  onSave,
  onUpload,
}: {
  settings: Settings;
  onSave: (patch: Patch) => Promise<void>;
  onUpload: (file: File) => Promise<void>;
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
    <section className="grid gap-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm lg:grid-cols-2">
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

      <div className="flex items-center gap-3 lg:col-span-2">
        <button
          onClick={save}
          disabled={busy}
          className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700 disabled:opacity-60"
        >
          {busy ? "Saving…" : "Save settings"}
        </button>
        {saved && <span className="text-sm text-emerald-700">Saved</span>}
      </div>
    </section>
  );
}
