"use client";

import { animate, motion, useReducedMotion } from "motion/react";
import { useEffect, useState } from "react";
import type { Stats } from "@/lib/api";

function CountUp({ to, suffix = "" }: { to: number; suffix?: string }) {
  const reduce = useReducedMotion();
  const [value, setValue] = useState(reduce ? to : 0);
  useEffect(() => {
    if (reduce) {
      setValue(to);
      return;
    }
    const controls = animate(0, to, { duration: 0.9, ease: "easeOut", onUpdate: (v) => setValue(Math.round(v)) });
    return () => controls.stop();
  }, [to, reduce]);
  return (
    <>
      {value}
      {suffix}
    </>
  );
}

const CARDS = [
  {
    key: "apps",
    label: "Applications",
    tint: "bg-indigo-100 text-indigo-700",
    icon: <path d="M9 5h6M9 3h6a1 1 0 0 1 1 1v1H8V4a1 1 0 0 1 1-1zM6 5h12a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1zM9 12h6M9 16h4" />,
  },
  {
    key: "interviews",
    label: "Interviews",
    tint: "bg-violet-100 text-violet-700",
    icon: <path d="M17 20v-2a4 4 0 0 0-4-4H7a4 4 0 0 0-4 4v2M10 10a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM21 20v-2a4 4 0 0 0-3-3.9M16 2.1a4 4 0 0 1 0 7.8" />,
  },
  {
    key: "response",
    label: "Response rate",
    tint: "bg-sky-100 text-sky-700",
    icon: <path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z" />,
  },
  {
    key: "interview_rate",
    label: "Interview rate",
    tint: "bg-emerald-100 text-emerald-700",
    icon: <path d="M3 17l6-6 4 4 8-8M15 7h6v6" />,
  },
] as const;

export default function StatsBar({ stats }: { stats: Stats | null }) {
  if (!stats) return null;
  const values: Record<(typeof CARDS)[number]["key"], [number, string]> = {
    apps: [stats.total_applications, ""],
    interviews: [(stats.by_status.interview ?? 0) + (stats.by_status.offer ?? 0), ""],
    response: [Math.round(stats.response_rate * 100), "%"],
    interview_rate: [Math.round(stats.interview_rate * 100), "%"],
  };
  return (
    <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
      {CARDS.map((c, i) => (
        <motion.div
          key={c.key}
          initial={{ opacity: 0, y: 14 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.05 * i, type: "spring", stiffness: 140, damping: 20 }}
          whileHover={{ y: -3 }}
          className="flex items-center gap-4 rounded-2xl border border-slate-200/80 bg-white/80 p-4 shadow-sm backdrop-blur transition-shadow hover:shadow-md"
        >
          <span className={`inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-xl ${c.tint}`}>
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              {c.icon}
            </svg>
          </span>
          <div className="min-w-0">
            <p className="truncate text-xs font-medium text-slate-500">{c.label}</p>
            <p className="text-2xl font-bold tracking-tight text-slate-900 tabular-nums">
              <CountUp to={values[c.key][0]} suffix={values[c.key][1]} />
            </p>
          </div>
        </motion.div>
      ))}
    </div>
  );
}
