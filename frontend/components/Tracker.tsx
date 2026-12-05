"use client";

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

export default function Tracker({
  apps,
  onStatusChange,
}: {
  apps: Application[];
  onStatusChange: (id: number, status: string) => void;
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
                <article key={a.id} className="rounded-lg border border-slate-100 bg-slate-50 p-2">
                  <p className="text-sm font-medium">{a.company}</p>
                  <p className="text-xs text-slate-500">{a.role}</p>
                  <div className="mt-2 flex items-center justify-between gap-2">
                    <span className="text-[11px] text-slate-400">
                      {new Date(a.last_activity).toLocaleDateString("en-AU")}
                    </span>
                    <select
                      aria-label={`Status for ${a.company}`}
                      value={a.status}
                      onChange={(e) => onStatusChange(a.id, e.target.value)}
                      className="rounded border border-slate-200 bg-white px-1 py-0.5 text-[11px]"
                    >
                      {STATUSES.map((s) => (
                        <option key={s} value={s}>
                          {label(s)}
                        </option>
                      ))}
                    </select>
                  </div>
                </article>
              ))}
            </div>
          </section>
        );
      })}
    </div>
  );
}
