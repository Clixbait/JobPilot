"use client";

import { motion, useReducedMotion } from "motion/react";

/** Soft drifting colour glows over a faint dot grid. `subtle` for busy pages. */
export default function Backdrop({ subtle = false }: { subtle?: boolean }) {
  const reduce = useReducedMotion();
  const drift = (x: number[], y: number[], d: number) =>
    reduce
      ? {}
      : { animate: { x, y }, transition: { duration: d, repeat: Infinity, repeatType: "mirror" as const, ease: "easeInOut" as const } };
  const strength = subtle ? 0.55 : 1;
  return (
    <div aria-hidden="true" className="pointer-events-none fixed inset-0 -z-10 overflow-hidden">
      <div
        className="absolute inset-0"
        style={{
          opacity: 0.35 * strength,
          backgroundImage: "radial-gradient(var(--color-slate-300) 1px, transparent 1px)",
          backgroundSize: "22px 22px",
          maskImage: "radial-gradient(ellipse 70% 60% at 50% 20%, black, transparent)",
          WebkitMaskImage: "radial-gradient(ellipse 70% 60% at 50% 20%, black, transparent)",
        }}
      />
      <div style={{ opacity: strength }} className="absolute inset-0">
        <motion.div {...drift([0, 60, -20], [0, 30, 50], 18)} className="absolute -left-32 -top-32 h-[28rem] w-[28rem] rounded-full bg-indigo-300/40 blur-3xl" />
        <motion.div {...drift([0, -50, 20], [0, 40, -10], 22)} className="absolute -right-24 top-24 h-[24rem] w-[24rem] rounded-full bg-violet-300/35 blur-3xl" />
        <motion.div {...drift([0, 40, -30], [0, -30, 20], 26)} className="absolute bottom-0 left-1/3 h-[22rem] w-[22rem] rounded-full bg-sky-300/30 blur-3xl" />
      </div>
    </div>
  );
}
