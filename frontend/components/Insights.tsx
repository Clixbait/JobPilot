"use client";

import { useState } from "react";
import type { Insights as InsightsData } from "@/lib/api";

// Single-series charts: one hue (reference palette slot 1), text in text tokens.
const VIZ_STYLE = `
.viz-root {
  --series-1: #257de0;
  --series-muted: #b8c7da;
  --grid: #e5e7eb;
  --text-primary: #191919;
  --text-secondary: #666666;
}
.dark .viz-root {
  --series-1: #338ced;
  --series-muted: #3b4a5e;
  --grid: #2b3342;
  --text-primary: #efefef;
  --text-secondary: #9c9c9c;
}`;

const pct = (n: number | null) => (n === null ? "–" : `${Math.round(n * 100)}%`);
const weekLabel = (iso: string) => new Date(`${iso}T00:00:00`).toLocaleDateString("en-AU", { day: "numeric", month: "short" });
const SMALL_SAMPLE = 5;

function Tooltip({ children }: { children: React.ReactNode }) {
  return (
    <div
      role="tooltip"
      className="pointer-events-none absolute bottom-full left-1/2 z-10 mb-2 -translate-x-1/2 whitespace-nowrap rounded-md bg-slate-900 px-2 py-1 text-xs text-white shadow-lg"
    >
      {children}
    </div>
  );
}

function StatTile({ label, value, note }: { label: string; value: string; note?: string }) {
  return (
    <div className="rounded-lg border border-slate-100 bg-slate-50/60 p-3">
      <p className="text-xs text-slate-500">{label}</p>
      <p className="mt-0.5 text-2xl font-semibold text-[var(--text-primary)]">{value}</p>
      {note && <p className="mt-0.5 text-xs text-slate-500">{note}</p>}
    </div>
  );
}

function WeeklyChart({ weekly }: { weekly: InsightsData["weekly"] }) {
  const [hover, setHover] = useState<number | null>(null);
  const max = Math.max(1, ...weekly.map((w) => w.count));
  const top = max <= 4 ? max : Math.ceil(max / 5) * 5; // clean axis maximum
  return (
    <figure>
      <figcaption className="mb-2 text-sm font-medium text-slate-700">Applications per week</figcaption>
      <div className="relative h-36">
        {/* recessive gridlines at 0, half, top */}
        {[1, 0.5, 0].map((f) => (
          <div key={f} className="absolute inset-x-0 border-t border-[var(--grid)]" style={{ bottom: `${f * 100}%` }}>
            {f > 0 && <span className="absolute -top-2 right-full mr-1 text-[10px] text-[var(--text-secondary)]">{Math.round(top * f)}</span>}
          </div>
        ))}
        <div className="absolute inset-0 flex items-end gap-1 pl-1">
          {weekly.map((w, i) => (
            <div
              key={w.week_start}
              className="relative flex h-full flex-1 items-end justify-center"
              onMouseEnter={() => setHover(i)}
              onMouseLeave={() => setHover(null)}
            >
              {hover === i && (
                <Tooltip>
                  Week of {weekLabel(w.week_start)}: <b>{w.count}</b> application{w.count === 1 ? "" : "s"}
                </Tooltip>
              )}
              <div
                className="w-full max-w-6 rounded-t transition-[height,opacity] duration-500"
                style={{
                  height: `${(w.count / top) * 100}%`,
                  minHeight: w.count ? 3 : 0,
                  background: "var(--series-1)",
                  opacity: hover === null || hover === i ? 1 : 0.55,
                }}
              />
            </div>
          ))}
        </div>
      </div>
      <div className="mt-1 flex gap-1 pl-1 text-[10px] text-[var(--text-secondary)]">
        {weekly.map((w, i) => (
          <span key={w.week_start} className="flex-1 text-center">
            {i % 3 === 0 || i === weekly.length - 1 ? (i === weekly.length - 1 ? "This wk" : weekLabel(w.week_start)) : ""}
          </span>
        ))}
      </div>
    </figure>
  );
}

function HBars({
  title,
  rows,
}: {
  title: string;
  rows: { key: string; label: string; value: number; display: string; detail: string; muted?: boolean }[];
}) {
  const [hover, setHover] = useState<string | null>(null);
  const max = Math.max(1e-9, ...rows.map((r) => r.value));
  return (
    <figure>
      <figcaption className="mb-2 text-sm font-medium text-slate-700">{title}</figcaption>
      <div className="space-y-1.5">
        {rows.map((r) => (
          <div
            key={r.key}
            className="relative flex items-center gap-2"
            onMouseEnter={() => setHover(r.key)}
            onMouseLeave={() => setHover(null)}
          >
            {hover === r.key && <Tooltip>{r.detail}</Tooltip>}
            <span className="w-28 shrink-0 truncate text-xs text-[var(--text-secondary)]">{r.label}</span>
            <div className="relative h-5 flex-1">
              <div
                className="h-full rounded-r transition-[width] duration-500"
                style={{
                  width: `${(r.value / max) * 100}%`,
                  minWidth: r.value ? 3 : 0,
                  background: r.muted ? "var(--series-muted)" : "var(--series-1)",
                }}
              />
            </div>
            <span className="w-20 shrink-0 text-right text-xs tabular-nums text-[var(--text-primary)]">{r.display}</span>
          </div>
        ))}
      </div>
    </figure>
  );
}

function DataTables({ data }: { data: InsightsData }) {
  const th = "px-2 py-1 text-left font-medium text-slate-500";
  const td = "px-2 py-1 tabular-nums";
  return (
    <div className="grid gap-4 text-xs md:grid-cols-2">
      <table>
        <caption className="mb-1 text-left text-sm font-medium text-slate-700">Applications per week</caption>
        <thead><tr><th className={th}>Week of</th><th className={th}>Applications</th></tr></thead>
        <tbody>{data.weekly.map((w) => <tr key={w.week_start}><td className={td}>{weekLabel(w.week_start)}</td><td className={td}>{w.count}</td></tr>)}</tbody>
      </table>
      <div className="space-y-4">
        <table>
          <caption className="mb-1 text-left text-sm font-medium text-slate-700">Funnel</caption>
          <thead><tr><th className={th}>Stage</th><th className={th}>Applications</th><th className={th}>% of applied</th></tr></thead>
          <tbody>{data.funnel.map((f) => <tr key={f.stage}><td className={td}>{f.stage}</td><td className={td}>{f.count}</td><td className={td}>{pct(data.total ? f.count / data.total : null)}</td></tr>)}</tbody>
        </table>
        <table>
          <caption className="mb-1 text-left text-sm font-medium text-slate-700">By source</caption>
          <thead><tr><th className={th}>Source</th><th className={th}>Applied</th><th className={th}>Responses</th><th className={th}>Interviews</th><th className={th}>Rate</th></tr></thead>
          <tbody>{data.by_source.map((s) => <tr key={s.source}><td className={td}>{s.label}</td><td className={td}>{s.applications}</td><td className={td}>{s.responses}</td><td className={td}>{s.interviews}</td><td className={td}>{pct(s.response_rate)}</td></tr>)}</tbody>
        </table>
      </div>
    </div>
  );
}

export default function Insights({ data }: { data: InsightsData | null }) {
  const [asTable, setAsTable] = useState(false);
  if (!data) return null;

  const fe = data.followup_effect;
  const w = fe.with_followup;
  const wo = fe.without_followup;
  const enough = w.applications >= SMALL_SAMPLE && wo.applications >= SMALL_SAMPLE;
  let effectNote = "Needs ~5 applications in each group to compare";
  if (enough && w.response_rate !== null && wo.response_rate !== null) {
    effectNote =
      wo.response_rate === 0
        ? w.response_rate > 0
          ? "Only followed-up applications have had replies"
          : "No replies in either group yet"
        : w.response_rate >= wo.response_rate
          ? `${(w.response_rate / wo.response_rate).toFixed(1)}× the reply rate when you follow up`
          : "Following up hasn't helped so far";
  }
  const thisWeek = data.weekly.at(-1)?.count ?? 0;

  return (
    <section className="viz-root rounded-2xl border border-slate-200/80 bg-white/80 p-5 shadow-sm backdrop-blur">
      <style>{VIZ_STYLE}</style>
      <header className="mb-3 flex items-center justify-between">
        <h2 className="text-xl font-bold tracking-tight text-slate-900">Insights</h2>
        <button
          onClick={() => setAsTable((v) => !v)}
          aria-pressed={asTable}
          className="rounded-lg border border-slate-200 px-2.5 py-1 text-xs text-slate-600 hover:bg-slate-50"
        >
          {asTable ? "Show charts" : "Show as table"}
        </button>
      </header>

      {data.total === 0 ? (
        <p className="py-8 text-center text-sm text-slate-500">Insights appear once you have a few applications in the tracker.</p>
      ) : (
        <div className="space-y-5">
          <div className="grid gap-3 sm:grid-cols-3">
            <StatTile label="Applied this week" value={String(thisWeek)} note={`${data.total} in total`} />
            <StatTile
              label="Reply rate: followed up vs not"
              value={`${pct(w.response_rate)} vs ${pct(wo.response_rate)}`}
              note={effectNote}
            />
            <StatTile
              label="Typical time to hear back"
              value={data.reply_time.median_days === null ? "–" : `${data.reply_time.median_days} days`}
              note={data.reply_time.sample ? `Median of ${data.reply_time.sample} replies` : "No replies yet"}
            />
          </div>

          {asTable ? (
            <DataTables data={data} />
          ) : (
            <>
              <WeeklyChart weekly={data.weekly} />
              <div className="grid gap-6 md:grid-cols-2">
                <HBars
                  title="Funnel"
                  rows={data.funnel.map((f) => ({
                    key: f.stage,
                    label: f.stage,
                    value: f.count,
                    display: f.stage === "Applied" ? String(f.count) : `${f.count} · ${pct(data.total ? f.count / data.total : null)}`,
                    detail: `${f.stage}: ${f.count} of ${data.total} applications`,
                  }))}
                />
                <HBars
                  title="Response rate by source"
                  rows={data.by_source.map((s) => ({
                    key: s.source,
                    label: s.label,
                    value: s.response_rate ?? 0,
                    display: `${pct(s.response_rate)} · ${s.responses}/${s.applications}`,
                    detail: `${s.label}: ${s.responses} responses, ${s.interviews} interviews from ${s.applications} applications${
                      s.applications < SMALL_SAMPLE ? " (small sample)" : ""
                    }`,
                    muted: s.applications < SMALL_SAMPLE,
                  }))}
                />
              </div>
              {data.by_source.some((s) => s.applications < SMALL_SAMPLE) && (
                <p className="text-xs text-slate-400">Lighter bars: fewer than {SMALL_SAMPLE} applications, so the rate isn&apos;t reliable yet.</p>
              )}
            </>
          )}
        </div>
      )}
    </section>
  );
}
