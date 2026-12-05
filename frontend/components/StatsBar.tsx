import type { Stats } from "@/lib/api";

function Card({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <p className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</p>
      <p className="mt-1 text-2xl font-semibold">{value}</p>
    </div>
  );
}

const pct = (n: number) => `${Math.round(n * 100)}%`;

export default function StatsBar({ stats }: { stats: Stats | null }) {
  if (!stats) return null;
  return (
    <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
      <Card label="Applications" value={stats.total_applications} />
      <Card label="Interviews" value={(stats.by_status.interview ?? 0) + (stats.by_status.offer ?? 0)} />
      <Card label="Response rate" value={pct(stats.response_rate)} />
      <Card label="Interview rate" value={pct(stats.interview_rate)} />
    </div>
  );
}
