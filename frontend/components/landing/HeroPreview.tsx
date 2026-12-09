"use client";

import { AnimatePresence, LayoutGroup, motion, useReducedMotion } from "motion/react";
import { useEffect, useState } from "react";

/** A looping mini-demo: an email arrives, the AI sorts it, the tracker updates,
 *  and a follow-up goes out. Purely decorative; all data is made up. */

type Col = "applied" | "followed" | "interview";
const COLS: { key: Col; label: string; dot: string }[] = [
  { key: "applied", label: "Applied", dot: "bg-sky-500" },
  { key: "followed", label: "Followed up", dot: "bg-cyan-500" },
  { key: "interview", label: "Interview", dot: "bg-indigo-500" },
];
const LAST_STEP = 5;
const STEP_MS = 1900;

function cardsFor(step: number) {
  return [
    { id: "harbour", company: "Harbourline Bank", role: "Tech Graduate", col: (step >= 3 ? "interview" : "applied") as Col },
    { id: "koala", company: "Koala Analytics", role: "Data Engineer", col: (step >= 4 ? "followed" : "applied") as Col },
    { id: "cockatoo", company: "Cockatoo Cloud", role: "Cloud Engineer", col: "followed" as Col },
    { id: "bluegum", company: "Bluegum Software", role: "Grad SWE", col: "interview" as Col },
  ];
}

export default function HeroPreview() {
  const reduce = useReducedMotion();
  const [step, setStep] = useState(0);
  const [cycle, setCycle] = useState(0);

  useEffect(() => {
    if (reduce) {
      setStep(4);
      return;
    }
    const t = setTimeout(() => {
      if (step >= LAST_STEP) {
        setStep(0);
        setCycle((c) => c + 1);
      } else setStep(step + 1);
    }, step === 0 ? 1200 : STEP_MS);
    return () => clearTimeout(t);
  }, [step, reduce]);

  const cards = cardsFor(step);

  return (
    <div className="relative">
      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white/90 shadow-2xl shadow-indigo-500/10 backdrop-blur">
        {/* window chrome */}
        <div className="flex items-center gap-1.5 border-b border-slate-200 px-4 py-3">
          <span className="h-2.5 w-2.5 rounded-full bg-rose-400" />
          <span className="h-2.5 w-2.5 rounded-full bg-amber-400" />
          <span className="h-2.5 w-2.5 rounded-full bg-emerald-400" />
          <span className="ml-3 text-xs text-slate-500">JobPilot · Dashboard</span>
        </div>

        <AnimatePresence mode="wait">
          <motion.div
            key={cycle}
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.35 }}
            className="space-y-4 p-4"
          >
            {/* inbox */}
            <div>
              <p className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-500">Inbox</p>
              <div className="space-y-1.5">
                <AnimatePresence initial={false}>
                  {step >= 1 && (
                    <motion.div
                      key="new-mail"
                      initial={{ opacity: 0, y: -14, height: 0 }}
                      animate={{ opacity: 1, y: 0, height: "auto" }}
                      transition={{ type: "spring", stiffness: 260, damping: 24 }}
                    >
                      <EmailRow
                        from="Harbourline Bank"
                        subject="Interview invitation: Tech Graduate"
                        fresh
                        tag={
                          step >= 2 ? (
                            <motion.span
                              initial={{ scale: 0.6, opacity: 0 }}
                              animate={{ scale: 1, opacity: 1 }}
                              className="rounded-full bg-indigo-100 px-2 py-0.5 text-[10px] font-semibold text-indigo-700"
                            >
                              ✓ Interview
                            </motion.span>
                          ) : (
                            <span className="relative overflow-hidden rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-medium text-slate-500">
                              AI sorting…
                              <motion.span
                                className="absolute inset-y-0 -left-1/2 w-1/2 bg-gradient-to-r from-transparent via-white/70 to-transparent"
                                animate={{ x: ["0%", "300%"] }}
                                transition={{ repeat: Infinity, duration: 1.1, ease: "linear" }}
                              />
                            </span>
                          )
                        }
                      />
                    </motion.div>
                  )}
                </AnimatePresence>
                <EmailRow
                  from="Bluegum Software"
                  subject="Your offer from Bluegum"
                  tag={<span className="rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-semibold text-emerald-700">Offer</span>}
                />
                <EmailRow
                  from="Weekly digest"
                  subject="10 tips for your best week"
                  muted
                  tag={<span className="rounded-full bg-slate-100 px-2 py-0.5 text-[10px] text-slate-500">Skipped free</span>}
                />
              </div>
            </div>

            {/* board */}
            <LayoutGroup>
              <div className="grid grid-cols-3 gap-2">
                {COLS.map((c) => (
                  <div key={c.key} className="min-h-[136px] rounded-xl bg-slate-50 p-2">
                    <p className="mb-2 flex items-center gap-1.5 text-[11px] font-semibold text-slate-600">
                      <span className={`h-1.5 w-1.5 rounded-full ${c.dot}`} />
                      {c.label}
                    </p>
                    <div className="space-y-1.5">
                      {cards
                        .filter((card) => card.col === c.key)
                        .map((card) => {
                          const moved = (card.id === "harbour" && step === 3) || (card.id === "koala" && step === 4);
                          return (
                            <motion.div
                              layout
                              layoutId={`${cycle}-${card.id}`}
                              key={card.id}
                              transition={{ type: "spring", stiffness: 300, damping: 28 }}
                              className={`rounded-lg border bg-white p-2 shadow-sm ${
                                moved ? "border-indigo-300 ring-2 ring-indigo-200" : "border-slate-200"
                              }`}
                            >
                              <p className="truncate text-[11px] font-semibold text-slate-800">{card.company}</p>
                              <p className="truncate text-[10px] text-slate-500">{card.role}</p>
                            </motion.div>
                          );
                        })}
                    </div>
                  </div>
                ))}
              </div>
            </LayoutGroup>
          </motion.div>
        </AnimatePresence>
      </div>

      {/* floating toasts */}
      <AnimatePresence>
        {step >= 4 && (
          <motion.div
            key={`toast-${cycle}`}
            initial={{ opacity: 0, y: 12, scale: 0.95 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 8 }}
            transition={{ type: "spring", stiffness: 260, damping: 22 }}
            className="absolute -bottom-5 -left-4 flex items-center gap-2 rounded-xl border border-emerald-200 bg-white px-3 py-2 shadow-lg sm:-left-8"
          >
            <span className="flex h-6 w-6 items-center justify-center rounded-full bg-emerald-100 text-xs text-emerald-700">✓</span>
            <span className="text-xs">
              <span className="font-semibold text-slate-800">Follow-up sent</span>
              <span className="block text-slate-500">Koala Analytics · resume attached</span>
            </span>
          </motion.div>
        )}
      </AnimatePresence>
      <AnimatePresence>
        {step >= 3 && (
          <motion.div
            key={`event-${cycle}`}
            initial={{ opacity: 0, y: -10, scale: 0.95 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0 }}
            transition={{ type: "spring", stiffness: 260, damping: 22, delay: 0.25 }}
            className="absolute -right-3 -top-5 flex items-center gap-2 rounded-xl border border-indigo-200 bg-white px-3 py-2 shadow-lg sm:-right-6"
          >
            <span className="flex h-6 w-6 items-center justify-center rounded-full bg-indigo-100 text-indigo-700">
              <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <rect x="3" y="5" width="18" height="16" rx="2" />
                <path d="M16 3v4M8 3v4M3 10h18" />
              </svg>
            </span>
            <span className="text-xs">
              <span className="font-semibold text-slate-800">Interview added</span>
              <span className="block text-slate-500">Fri 10:00 am · Harbourline</span>
            </span>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

function EmailRow({
  from,
  subject,
  tag,
  fresh,
  muted,
}: {
  from: string;
  subject: string;
  tag: React.ReactNode;
  fresh?: boolean;
  muted?: boolean;
}) {
  return (
    <div
      className={`flex items-center gap-3 rounded-lg border px-3 py-2 ${
        fresh ? "border-indigo-200 bg-indigo-50/60" : "border-slate-200 bg-white"
      } ${muted ? "opacity-60" : ""}`}
    >
      <span className={`h-2 w-2 shrink-0 rounded-full ${fresh ? "bg-indigo-500" : "bg-transparent"}`} />
      <div className="min-w-0 flex-1">
        <p className="truncate text-xs font-semibold text-slate-800">{from}</p>
        <p className="truncate text-[11px] text-slate-500">{subject}</p>
      </div>
      {tag}
    </div>
  );
}
