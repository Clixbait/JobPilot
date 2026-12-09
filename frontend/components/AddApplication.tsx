"use client";

import { useState } from "react";
import { SOURCE_LABELS, type NewApplication } from "@/lib/api";

export default function AddApplication({
  onAdd,
  onClose,
}: {
  onAdd: (app: NewApplication) => Promise<void>;
  onClose: () => void;
}) {
  const today = new Date().toISOString().slice(0, 10);
  const [form, setForm] = useState({
    company: "",
    role: "",
    applied_on: today,
    source: "company",
    contact_email: "",
    job_description: "",
  });
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) =>
    setForm({ ...form, [k]: e.target.value });

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      await onAdd({
        company: form.company.trim(),
        role: form.role.trim() || "Unknown role",
        applied_on: form.applied_on ? new Date(form.applied_on).toISOString() : undefined,
        source: form.source,
        contact_email: form.contact_email.trim() || undefined,
        job_description: form.job_description.trim() || undefined,
      });
      onClose();
    } catch {
      // Error is shown on the dashboard; keep the form open so nothing is lost.
    } finally {
      setBusy(false);
    }
  };

  const input = "mt-1 w-full rounded-lg border border-slate-200 px-3 py-2";
  return (
    <form onSubmit={submit} className="grid gap-3 rounded-2xl border border-indigo-200 bg-white/80 p-5 shadow-sm backdrop-blur sm:grid-cols-2">
      <h3 className="font-semibold sm:col-span-2">Add an application</h3>
      <label className="text-sm">
        Company *
        <input required value={form.company} onChange={set("company")} className={input} />
      </label>
      <label className="text-sm">
        Role
        <input value={form.role} onChange={set("role")} placeholder="Graduate Software Engineer" className={input} />
      </label>
      <label className="text-sm">
        Applied on
        <input type="date" value={form.applied_on} onChange={set("applied_on")} className={input} />
      </label>
      <label className="text-sm">
        Applied through
        <select value={form.source} onChange={set("source")} className={input}>
          {Object.entries(SOURCE_LABELS).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </select>
      </label>
      <label className="text-sm">
        Contact email (optional)
        <input
          type="email"
          value={form.contact_email}
          onChange={set("contact_email")}
          placeholder="Leave blank to look it up"
          className={input}
        />
      </label>
      <label className="text-sm sm:col-span-2">
        Job description (optional, makes the cover letter much better)
        <textarea rows={4} value={form.job_description} onChange={set("job_description")} className={input} />
      </label>
      <div className="flex gap-2 sm:col-span-2">
        <button
          disabled={busy}
          className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-500 disabled:opacity-60"
        >
          {busy ? "Adding…" : "Add application"}
        </button>
        <button type="button" onClick={onClose} className="rounded-lg px-3 py-2 text-sm text-slate-600 hover:bg-slate-100">
          Cancel
        </button>
      </div>
    </form>
  );
}
