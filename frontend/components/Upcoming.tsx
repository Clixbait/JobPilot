"use client";

import { AnimatePresence, motion } from "motion/react";
import { useMemo, useState } from "react";
import type { AgendaItem, Application, NewEvent } from "@/lib/api";

const KIND: Record<AgendaItem["kind"], { label: string; chip: string; icon: string }> = {
  interview: { label: "Interview", chip: "bg-indigo-100 text-indigo-700", icon: "👥" },
  assessment: { label: "Assessment", chip: "bg-amber-100 text-amber-800", icon: "📝" },
  deadline: { label: "Deadline", chip: "bg-rose-100 text-rose-700", icon: "⏰" },
  other: { label: "Reminder", chip: "bg-slate-100 text-slate-600", icon: "📌" },
  followup: { label: "Follow-up", chip: "bg-cyan-100 text-cyan-800", icon: "↩︎" },
  followup_batch: { label: "Follow-ups", chip: "bg-cyan-100 text-cyan-800", icon: "↩︎" },
  send_draft: { label: "Draft waiting", chip: "bg-indigo-100 text-indigo-700", icon: "✉️" },
};

function startOfDay(d: Date) {
  return new Date(d.getFullYear(), d.getMonth(), d.getDate());
}

function groupOf(item: AgendaItem, today: Date): string {
  if (item.overdue) return "Overdue";
  const day = startOfDay(new Date(item.starts_at));
  const diff = Math.round((day.getTime() - today.getTime()) / 86_400_000);
  if (diff <= 0) return "Today";
  if (diff === 1) return "Tomorrow";
  if (diff < 7) return "This week";
  return "Later";
}
const GROUPS = ["Overdue", "Today", "Tomorrow", "This week", "Later"];

function when(item: AgendaItem, group: string) {
  const d = new Date(item.starts_at);
  const day =
    group === "Today" || group === "Tomorrow"
      ? ""
      : d.toLocaleDateString("en-AU", { weekday: "short", day: "numeric", month: "short" });
  if (item.kind === "followup_batch") return item.overdue ? "Overdue" : day || "Today";
  if (item.all_day || item.kind === "followup" || item.kind === "send_draft") return day || "All day";
  const t = d.toLocaleTimeString("en-AU", { hour: "numeric", minute: "2-digit" });
  return day ? `${day} · ${t}` : t;
}

function AddForm({ apps, onAdd, onClose }: { apps: Application[]; onAdd: (e: NewEvent) => Promise<void>; onClose: () => void }) {
  const [title, setTitle] = useState("");
  const [kind, setKind] = useState("interview");
  const [date, setDate] = useState(new Date().toISOString().slice(0, 10));
  const [time, setTime] = useState("");
  const [appId, setAppId] = useState("");
  const [busy, setBusy] = useState(false);
  const input = "w-full rounded-lg border border-slate-200 px-2 py-1.5 text-sm";

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      await onAdd({
        title: title.trim(),
        kind,
        start: time ? `${date}T${time}` : date,
        application_id: appId ? Number(appId) : undefined,
      });
      onClose();
    } catch {
      // error shown on the dashboard
    } finally {
      setBusy(false);
    }
  };

  return (
    <motion.form
      onSubmit={submit}
      initial={{ height: 0, opacity: 0 }}
      animate={{ height: "auto", opacity: 1 }}
      exit={{ height: 0, opacity: 0 }}
      className="overflow-hidden"
    >
      <div className="grid grid-cols-2 gap-2 rounded-lg bg-slate-50 p-3">
        <input required value={title} onChange={(e) => setTitle(e.target.value)} placeholder="e.g. Phone screen with Canva" className={`${input} col-span-2`} />
        <select value={kind} onChange={(e) => setKind(e.target.value)} className={input} aria-label="Type">
          <option value="interview">Interview</option>
          <option value="assessment">Assessment</option>
          <option value="deadline">Deadline</option>
          <option value="other">Reminder</option>
        </select>
        <select value={appId} onChange={(e) => setAppId(e.target.value)} className={input} aria-label="Application">
          <option value="">No application</option>
          {apps.map((a) => (
            <option key={a.id} value={a.id}>
              {a.company}
            </option>
          ))}
        </select>
        <input type="date" required value={date} onChange={(e) => setDate(e.target.value)} className={input} aria-label="Date" />
        <input type="time" value={time} onChange={(e) => setTime(e.target.value)} className={input} aria-label="Time (optional)" />
        <div className="col-span-2 flex gap-2">
          <button disabled={busy} className="rounded-lg bg-slate-900 px-3 py-1.5 text-sm font-medium text-white disabled:opacity-60">
            {busy ? "Adding…" : "Add"}
          </button>
          <button type="button" onClick={onClose} className="rounded-lg px-3 py-1.5 text-sm text-slate-600 hover:bg-white">
            Cancel
          </button>
        </div>
      </div>
    </motion.form>
  );
}

export default function Upcoming({
  items,
  apps,
  onOpenApp,
  onDone,
  onAdd,
  onRescan,
  onRunFollowups,
}: {
  items: AgendaItem[];
  apps: Application[];
  onOpenApp: (id: number) => void;
  onDone: (eventId: number) => Promise<void>;
  onAdd: (e: NewEvent) => Promise<void>;
  onRescan: () => Promise<void>;
  onRunFollowups: () => Promise<void>;
}) {
  const [adding, setAdding] = useState(false);
  const [scanning, setScanning] = useState(false);
  const today = startOfDay(new Date());

  const grouped = useMemo(() => {
    const g: Record<string, AgendaItem[]> = {};
    for (const item of items) (g[groupOf(item, today)] ??= []).push(item);
    return g;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [items]);

  const rescan = async () => {
    setScanning(true);
    try {
      await onRescan();
    } finally {
      setScanning(false);
    }
  };

  return (
    <section className="flex flex-col rounded-2xl border border-slate-200/80 bg-white/80 p-5 shadow-sm backdrop-blur">
      <header className="mb-3 flex items-center justify-between">
        <h2 className="text-xl font-bold tracking-tight text-slate-900">Upcoming</h2>
        <button onClick={() => setAdding((v) => !v)} className="text-sm font-medium text-indigo-600 hover:underline">
          {adding ? "Close" : "+ Add"}
        </button>
      </header>

      <AnimatePresence initial={false}>
        {adding && <AddForm key="add" apps={apps} onAdd={onAdd} onClose={() => setAdding(false)} />}
      </AnimatePresence>

      {items.length === 0 ? (
        <div className="flex flex-1 flex-col items-center justify-center gap-2 py-8 text-center text-sm text-slate-500">
          <p>Nothing coming up.</p>
          <p className="max-w-xs text-xs">Interview times and assessment deadlines from your emails, and follow-ups that are due, show up here.</p>
        </div>
      ) : (
        <div className="mt-1 max-h-[480px] space-y-4 overflow-y-auto pr-1 [scrollbar-width:thin]">
          {GROUPS.filter((g) => grouped[g]?.length).map((group) => (
            <div key={group}>
              <h3 className={`mb-1.5 text-xs font-semibold uppercase tracking-wide ${group === "Overdue" ? "text-rose-600" : "text-slate-400"}`}>
                {group}
              </h3>
              <ul className="space-y-1.5">
                <AnimatePresence initial={false}>
                  {grouped[group].map((item) => {
                    const k = KIND[item.kind];
                    return (
                      <motion.li
                        key={item.key}
                        layout="position"
                        initial={{ opacity: 0, y: -4 }}
                        animate={{ opacity: 1, y: 0 }}
                        exit={{ opacity: 0, x: 24, transition: { duration: 0.18 } }}
                        className="group flex items-start gap-2.5 rounded-lg border border-slate-100 p-2.5 hover:border-slate-200"
                      >
                        <span className="mt-0.5 text-base leading-none" aria-hidden>
                          {k.icon}
                        </span>
                        <button
                          onClick={() => item.application_id && onOpenApp(item.application_id)}
                          disabled={!item.application_id}
                          className="min-w-0 flex-1 text-left disabled:cursor-default"
                        >
                          <p className="truncate text-sm font-medium text-slate-800">
                            {item.kind === "followup" || item.kind === "send_draft"
                              ? item.company
                              : item.kind === "followup_batch"
                                ? item.title
                                : item.title}
                          </p>
                          <p className="truncate text-xs text-slate-500">
                            <span className={`mr-1.5 rounded-full px-1.5 py-px text-[10px] font-medium ${k.chip}`}>{k.label}</span>
                            {when(item, group)}
                            {item.company && item.kind !== "followup" && item.kind !== "send_draft" && !item.title.includes(item.company)
                              ? ` · ${item.company}`
                              : ""}
                          </p>
                        </button>
                        <div className="flex shrink-0 items-center gap-1">
                          {item.calendar_url && (
                            <a
                              href={item.calendar_url}
                              target="_blank"
                              rel="noreferrer"
                              title="Add to Google Calendar"
                              aria-label={`Add ${item.title} to Google Calendar`}
                              className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
                            >
                              <svg viewBox="0 0 20 20" className="h-4 w-4" fill="currentColor" aria-hidden>
                                <path d="M6 2a1 1 0 0 1 1 1v1h6V3a1 1 0 1 1 2 0v1h1a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h1V3a1 1 0 0 1 1-1Zm10 7H4v7h12V9Zm-6 1a1 1 0 0 1 1 1v1h1a1 1 0 1 1 0 2h-1v1a1 1 0 1 1-2 0v-1H8a1 1 0 1 1 0-2h1v-1a1 1 0 0 1 1-1Z" />
                              </svg>
                            </a>
                          )}
                          {item.kind === "followup_batch" && (
                            <button
                              onClick={onRunFollowups}
                              className="rounded px-1.5 py-0.5 text-xs font-medium text-indigo-600 hover:bg-indigo-50"
                            >
                              Run
                            </button>
                          )}
                          {item.kind === "send_draft" && (
                            <a
                              href="https://mail.google.com/mail/u/0/#drafts"
                              target="_blank"
                              rel="noreferrer"
                              className="rounded px-1.5 py-0.5 text-xs font-medium text-indigo-600 hover:bg-indigo-50"
                            >
                              Open
                            </a>
                          )}
                          {item.event_id !== null && (
                            <button
                              onClick={() => onDone(item.event_id!)}
                              title="Mark done"
                              aria-label={`Mark ${item.title} done`}
                              className="rounded p-1 text-slate-400 hover:bg-emerald-50 hover:text-emerald-600"
                            >
                              <svg viewBox="0 0 20 20" className="h-4 w-4" fill="currentColor" aria-hidden>
                                <path d="M16.7 5.3a1 1 0 0 1 0 1.4l-8 8a1 1 0 0 1-1.4 0l-4-4a1 1 0 1 1 1.4-1.4L8 12.6l7.3-7.3a1 1 0 0 1 1.4 0Z" />
                              </svg>
                            </button>
                          )}
                        </div>
                      </motion.li>
                    );
                  })}
                </AnimatePresence>
              </ul>
            </div>
          ))}
        </div>
      )}

      <button
        onClick={rescan}
        disabled={scanning}
        className="mt-3 self-start text-xs text-slate-500 hover:text-indigo-600 disabled:opacity-60"
      >
        {scanning ? "Scanning emails for dates…" : "↻ Scan older emails for interview dates & deadlines"}
      </button>
    </section>
  );
}
