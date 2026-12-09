"use client";

import { useMemo, useState } from "react";
import { STATUSES, type Application } from "@/lib/api";
import { FollowupBadge, STATUS_DOT, SourceTag, ago, followupInfo, sourceLabel, statusLabel } from "./meta";

type SortKey = "company" | "role" | "source" | "status" | "last_activity" | "followup";

const STATUS_ORDER = Object.fromEntries(STATUSES.map((s, i) => [s, i]));

function sortValue(a: Application, key: SortKey): string | number {
  switch (key) {
    case "status":
      return STATUS_ORDER[a.status] ?? 99;
    case "last_activity":
      return new Date(a.last_activity).getTime();
    case "source":
      return sourceLabel(a.source);
    case "followup": {
      if (a.followup_due_at) return new Date(a.followup_due_at).getTime();
      return followupInfo(a) ? 9e15 : 9.9e15;
    }
    default:
      return (a[key] ?? "").toLowerCase();
  }
}

export default function ListView({
  apps,
  onOpen,
  onStatusChange,
}: {
  apps: Application[];
  onOpen: (id: number) => void;
  onStatusChange: (id: number, status: string) => void;
}) {
  const [sort, setSort] = useState<{ key: SortKey; dir: 1 | -1 }>({ key: "last_activity", dir: -1 });

  const rows = useMemo(() => {
    const out = [...apps];
    out.sort((a, b) => {
      const va = sortValue(a, sort.key);
      const vb = sortValue(b, sort.key);
      return (va < vb ? -1 : va > vb ? 1 : 0) * sort.dir;
    });
    return out;
  }, [apps, sort]);

  const header = (key: SortKey, label: string, className = "") => {
    const activeKey = sort.key === key;
    return (
      <th
        scope="col"
        aria-sort={activeKey ? (sort.dir === 1 ? "ascending" : "descending") : "none"}
        className={`sticky top-0 z-10 bg-slate-50 px-3 py-2 text-left text-xs font-semibold uppercase tracking-wide text-slate-500 ${className}`}
      >
        <button
          onClick={() => setSort((s) => ({ key, dir: s.key === key ? ((-s.dir) as 1 | -1) : key === "last_activity" ? -1 : 1 }))}
          className="inline-flex items-center gap-1 hover:text-slate-800"
        >
          {label}
          <span className={`text-[10px] ${activeKey ? "opacity-100" : "opacity-0"}`}>{sort.dir === 1 ? "▲" : "▼"}</span>
        </button>
      </th>
    );
  };

  if (apps.length === 0) {
    return (
      <p className="rounded-xl border border-dashed border-slate-300 bg-white p-6 text-center text-sm text-slate-500">
        No applications match.
      </p>
    );
  }

  return (
    <div className="max-h-[calc(100vh-260px)] overflow-auto rounded-2xl border border-slate-200/80 bg-white/80 shadow-sm backdrop-blur [scrollbar-width:thin]">
      <table className="w-full min-w-[760px] border-collapse text-sm">
        <thead>
          <tr className="border-b border-slate-200">
            {header("company", "Company")}
            {header("role", "Role")}
            {header("source", "Source")}
            {header("status", "Status")}
            {header("last_activity", "Last activity")}
            {header("followup", "Follow-up")}
          </tr>
        </thead>
        <tbody>
          {rows.map((a) => (
            <tr
              key={a.id}
              onClick={() => onOpen(a.id)}
              className="cursor-pointer border-b border-slate-100 last:border-0 hover:bg-indigo-50/40"
            >
              <td className="max-w-[200px] truncate px-3 py-2 font-medium text-slate-800">{a.company}</td>
              <td className="max-w-[260px] truncate px-3 py-2 text-slate-600">{a.role}</td>
              <td className="px-3 py-2">
                <SourceTag source={a.source} small />
              </td>
              <td className="px-3 py-2" onClick={(e) => e.stopPropagation()}>
                <label className="inline-flex items-center gap-1.5">
                  <span className={`h-2 w-2 rounded-full ${STATUS_DOT[a.status]}`} aria-hidden />
                  <select
                    aria-label={`Status for ${a.company}`}
                    value={a.status}
                    onChange={(e) => onStatusChange(a.id, e.target.value)}
                    className="cursor-pointer rounded border border-transparent bg-transparent py-0.5 text-sm hover:border-slate-200"
                  >
                    {STATUSES.map((s) => (
                      <option key={s} value={s}>
                        {statusLabel(s)}
                      </option>
                    ))}
                  </select>
                </label>
              </td>
              <td className="whitespace-nowrap px-3 py-2 text-slate-500">{ago(a.last_activity)}</td>
              <td className="px-3 py-2">
                <FollowupBadge app={a} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
