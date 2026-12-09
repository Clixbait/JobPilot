"use client";

import { MotionConfig, motion, useReducedMotion, type Variants } from "motion/react";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import HeroPreview from "@/components/landing/HeroPreview";
import Logo from "@/components/Logo";
import ThemeToggle from "@/components/ThemeToggle";
import { api } from "@/lib/api";

const rise: Variants = {
  hidden: { opacity: 0, y: 18 },
  show: { opacity: 1, y: 0, transition: { type: "spring", stiffness: 120, damping: 20 } },
};
const stagger: Variants = { hidden: {}, show: { transition: { staggerChildren: 0.09, delayChildren: 0.05 } } };

const FEATURES = [
  {
    title: "Inbox triage",
    body: "Recruiter emails sorted into interviews, assessments, offers and rejections. Receipts and newsletters are skipped for free.",
    icon: <path d="M4 13h4l2 3h4l2-3h4M5 5h14l1 8v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1v-5z" />,
    tint: "bg-indigo-100 text-indigo-700",
  },
  {
    title: "Auto follow-ups",
    body: "Heard nothing in 3 days? JobPilot follows up in the same thread, or finds the careers inbox and sends your resume.",
    icon: <path d="M22 2 11 13M22 2l-7 20-4-9-9-4z" />,
    tint: "bg-cyan-100 text-cyan-700",
  },
  {
    title: "Never miss a date",
    body: "Interview times and assessment deadlines are pulled from emails into your agenda, one click from Google Calendar.",
    icon: <path d="M8 3v4M16 3v4M3 10h18M5 5h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2z" />,
    tint: "bg-amber-100 text-amber-700",
  },
  {
    title: "Insights",
    body: "See which job boards actually reply, whether following up helps, and how long companies take to get back.",
    icon: <path d="M4 20V10M10 20V4M16 20v-7M22 20H2" />,
    tint: "bg-emerald-100 text-emerald-700",
  },
];

const STEPS = [
  { n: "1", title: "Connect Gmail", body: "Sign in with Google. Tokens are encrypted, and nothing is sent without your say-so." },
  { n: "2", title: "JobPilot sorts it", body: "Every 30 minutes it reads new job emails and updates your board." },
  { n: "3", title: "Follow-ups go out", body: "Quiet applications get a polite nudge, drafted or sent automatically." },
];

function Icon({ children }: { children: React.ReactNode }) {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {children}
    </svg>
  );
}

function Background() {
  const reduce = useReducedMotion();
  const drift = (x: number[], y: number[], d: number) =>
    reduce ? {} : { animate: { x, y }, transition: { duration: d, repeat: Infinity, repeatType: "mirror" as const, ease: "easeInOut" as const } };
  return (
    <div aria-hidden="true" className="pointer-events-none absolute inset-0 -z-10 overflow-hidden">
      <div
        className="absolute inset-0 opacity-[0.35]"
        style={{
          backgroundImage: "radial-gradient(var(--color-slate-300) 1px, transparent 1px)",
          backgroundSize: "22px 22px",
          maskImage: "radial-gradient(ellipse 70% 60% at 50% 30%, black, transparent)",
          WebkitMaskImage: "radial-gradient(ellipse 70% 60% at 50% 30%, black, transparent)",
        }}
      />
      <motion.div {...drift([0, 60, -20], [0, 30, 50], 18)} className="absolute -left-32 -top-32 h-[28rem] w-[28rem] rounded-full bg-indigo-300/40 blur-3xl" />
      <motion.div {...drift([0, -50, 20], [0, 40, -10], 22)} className="absolute -right-24 top-24 h-[24rem] w-[24rem] rounded-full bg-violet-300/35 blur-3xl" />
      <motion.div {...drift([0, 40, -30], [0, -30, 20], 26)} className="absolute bottom-0 left-1/3 h-[22rem] w-[22rem] rounded-full bg-sky-300/30 blur-3xl" />
    </div>
  );
}

function Landing() {
  const router = useRouter();
  const params = useSearchParams();
  const [checking, setChecking] = useState(true);
  const [startingDemo, setStartingDemo] = useState(false);
  const [demoError, setDemoError] = useState<string | null>(null);

  useEffect(() => {
    api
      .me()
      .then(() => router.replace("/dashboard"))
      .catch(() => setChecking(false));
  }, [router]);

  const tryDemo = async () => {
    setStartingDemo(true);
    setDemoError(null);
    try {
      await api.startDemo();
      router.push("/dashboard");
    } catch {
      setDemoError("Couldn't start the demo. Try again in a moment.");
      setStartingDemo(false);
    }
  };

  const buttons = (
    <div className="flex flex-wrap gap-3">
      <motion.a
        whileHover={{ y: -2 }}
        whileTap={{ scale: 0.97 }}
        href={api.loginUrl}
        className={`inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-3 font-medium text-white shadow-lg shadow-indigo-500/25 transition-colors hover:bg-indigo-500 ${
          checking ? "pointer-events-none opacity-60" : ""
        }`}
      >
        {checking ? "Checking session…" : "Connect Gmail"}
        {!checking && <span aria-hidden="true">→</span>}
      </motion.a>
      <motion.button
        whileHover={{ y: -2 }}
        whileTap={{ scale: 0.97 }}
        onClick={tryDemo}
        disabled={checking || startingDemo}
        className="inline-flex items-center rounded-xl border border-slate-300 bg-white/70 px-5 py-3 font-medium text-slate-800 backdrop-blur transition-colors hover:border-indigo-300 hover:text-indigo-700 disabled:opacity-60"
      >
        {startingDemo ? "Loading demo…" : "Try the demo"}
      </motion.button>
    </div>
  );

  return (
    <MotionConfig reducedMotion="user">
      <div className="relative isolate min-h-screen overflow-x-hidden">
        <Background />

        <nav className="mx-auto flex max-w-6xl items-center justify-between px-6 py-5">
          <Logo size={28} />
          <div className="flex items-center gap-2">
            <a href="https://github.com/Clixbait/JobPilot" className="hidden rounded-lg px-3 py-2 text-sm text-slate-600 hover:bg-slate-100 sm:block">
              GitHub
            </a>
            <ThemeToggle />
          </div>
        </nav>

        {/* hero */}
        <section className="mx-auto grid max-w-6xl items-center gap-14 px-6 pb-20 pt-10 lg:grid-cols-[1.05fr_1fr] lg:pt-16">
          <motion.div variants={stagger} initial="hidden" animate="show">
            <motion.p
              variants={rise}
              className="inline-flex items-center gap-2 rounded-full border border-indigo-200 bg-white/70 px-3 py-1 text-xs font-medium text-indigo-700 backdrop-blur"
            >
              <span className="relative flex h-2 w-2">
                <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-indigo-400 opacity-75" />
                <span className="relative inline-flex h-2 w-2 rounded-full bg-indigo-500" />
              </span>
              Invite-only beta · demo open to everyone
            </motion.p>
            <motion.h1 variants={rise} className="mt-5 text-4xl font-bold tracking-tight text-slate-900 sm:text-6xl">
              Your job search inbox,{" "}
              <span className="bg-linear-to-r from-indigo-600 via-violet-600 to-sky-500 bg-clip-text text-transparent">
                on autopilot.
              </span>
            </motion.h1>
            <motion.p variants={rise} className="mt-5 max-w-xl text-lg leading-relaxed text-slate-600">
              JobPilot reads your recruiter emails, keeps your application tracker up to date, puts interviews in your
              calendar and follows up when companies go quiet, so you can spend your time applying.
            </motion.p>

            {params.get("error") && (
              <motion.p variants={rise} className="mt-6 max-w-xl rounded-lg bg-red-50 p-3 text-sm text-red-700">
                {params.get("error") === "not_invited"
                  ? "JobPilot is invite-only for now, and that Google account isn't on the list. Ask Chris for an invite, or try the demo."
                  : "Google sign-in was cancelled. Try again when you're ready."}
              </motion.p>
            )}
            {params.get("deleted") && (
              <motion.p variants={rise} className="mt-6 max-w-xl rounded-lg bg-emerald-50 p-3 text-sm text-emerald-700">
                Your account and all its data have been deleted.
              </motion.p>
            )}

            <motion.div variants={rise} className="mt-8">
              {buttons}
              {demoError && <p className="mt-3 text-sm text-red-700">{demoError}</p>}
              <p className="mt-4 max-w-md text-xs leading-relaxed text-slate-500">
                No account needed for the demo: it loads sample data so you can try everything. Connecting Gmail shows
                Google&apos;s &quot;unverified app&quot; screen while JobPilot is in testing.
              </p>
            </motion.div>
          </motion.div>

          <motion.div
            initial={{ opacity: 0, y: 30, rotate: 1.5 }}
            animate={{ opacity: 1, y: 0, rotate: 0 }}
            transition={{ type: "spring", stiffness: 70, damping: 18, delay: 0.25 }}
            className="mx-auto w-full max-w-lg"
          >
            <HeroPreview />
          </motion.div>
        </section>

        {/* features */}
        <section className="mx-auto max-w-6xl px-6 py-16">
          <motion.div
            variants={stagger}
            initial="hidden"
            whileInView="show"
            viewport={{ once: true, margin: "-80px" }}
            className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4"
          >
            {FEATURES.map((f) => (
              <motion.div
                key={f.title}
                variants={rise}
                whileHover={{ y: -4 }}
                className="rounded-2xl border border-slate-200 bg-white/80 p-5 shadow-sm backdrop-blur transition-shadow hover:shadow-md"
              >
                <span className={`inline-flex h-10 w-10 items-center justify-center rounded-xl ${f.tint}`}>
                  <Icon>{f.icon}</Icon>
                </span>
                <h3 className="mt-4 font-semibold text-slate-900">{f.title}</h3>
                <p className="mt-1.5 text-sm leading-relaxed text-slate-600">{f.body}</p>
              </motion.div>
            ))}
          </motion.div>
        </section>

        {/* how it works */}
        <section className="mx-auto max-w-6xl px-6 py-16">
          <motion.h2
            initial={{ opacity: 0, y: 12 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true }}
            className="text-center text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl"
          >
            How it works
          </motion.h2>
          <div className="relative mt-10 grid gap-8 md:grid-cols-3">
            <motion.div
              aria-hidden="true"
              initial={{ scaleX: 0 }}
              whileInView={{ scaleX: 1 }}
              viewport={{ once: true }}
              transition={{ duration: 1.1, ease: "easeInOut", delay: 0.2 }}
              className="absolute left-[16%] right-[16%] top-6 hidden h-px origin-left bg-linear-to-r from-indigo-300 via-violet-300 to-sky-300 md:block"
            />
            {STEPS.map((s, i) => (
              <motion.div
                key={s.n}
                initial={{ opacity: 0, y: 16 }}
                whileInView={{ opacity: 1, y: 0 }}
                viewport={{ once: true }}
                transition={{ delay: 0.15 + i * 0.2, type: "spring", stiffness: 120, damping: 20 }}
                className="relative text-center"
              >
                <span className="relative mx-auto flex h-12 w-12 items-center justify-center rounded-full border border-indigo-200 bg-white text-lg font-bold text-indigo-700 shadow-sm">
                  {s.n}
                </span>
                <h3 className="mt-4 font-semibold text-slate-900">{s.title}</h3>
                <p className="mx-auto mt-1.5 max-w-xs text-sm leading-relaxed text-slate-600">{s.body}</p>
              </motion.div>
            ))}
          </div>
        </section>

        {/* closing CTA */}
        <section className="mx-auto max-w-6xl px-6 pb-16 pt-8">
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true }}
            className="flex flex-col items-center gap-6 rounded-3xl border border-indigo-200 bg-linear-to-br from-indigo-50 via-white to-sky-50 px-6 py-12 text-center"
          >
            <h2 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">See it with your own eyes</h2>
            <p className="max-w-lg text-slate-600">
              The demo loads a full job search: applications, interviews, follow-ups and insights. Drag things around, it&apos;s all yours.
            </p>
            {buttons}
          </motion.div>
        </section>

        <footer className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 border-t border-slate-200 px-6 py-8 text-xs text-slate-500">
          <span>Built by Chris with Next.js, FastAPI and PostgreSQL.</span>
          <span className="flex gap-4">
            <a href="/privacy" className="hover:text-slate-800">Privacy</a>
            <a href="/terms" className="hover:text-slate-800">Terms</a>
            <a href="https://github.com/Clixbait/JobPilot" className="hover:text-slate-800">GitHub</a>
          </span>
        </footer>
      </div>
    </MotionConfig>
  );
}

export default function Page() {
  return (
    <Suspense>
      <Landing />
    </Suspense>
  );
}
