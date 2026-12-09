"use client";

import {
  AnimatePresence,
  MotionConfig,
  motion,
  type Variants,
} from "motion/react";
import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import AddApplication from "@/components/AddApplication";
import Backdrop from "@/components/Backdrop";
import SettingsPanel from "@/components/SettingsPanel";
import StatsBar from "@/components/StatsBar";
import Insights from "@/components/Insights";
import ThemeToggle from "@/components/ThemeToggle";
import Tracker from "@/components/Tracker";
import Upcoming from "@/components/Upcoming";
import Logo from "@/components/Logo";
import {
  api,
  ApiError,
  type AgendaItem,
  type Application,
  type Email,
  type Insights as InsightsData,
  type NewEvent,
  type NewApplication,
  type Settings,
  type Stats,
  type User,
} from "@/lib/api";

export default function Dashboard() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [settings, setSettings] = useState<Settings | null>(null);
  const [emails, setEmails] = useState<Email[]>([]);
  const [apps, setApps] = useState<Application[]>([]);
  const [stats, setStats] = useState<Stats | null>(null);
  const [upcoming, setUpcoming] = useState<AgendaItem[]>([]);
  const [insights, setInsights] = useState<InsightsData | null>(null);
  const [openAppId, setOpenAppId] = useState<number | null>(null);
  const [needsReconnect, setNeedsReconnect] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [running, setRunning] = useState(false);
  const [showSettings, setShowSettings] = useState(false);
  const [showAdd, setShowAdd] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleError = useCallback(
    (e: unknown) => {
      if (e instanceof ApiError && e.status === 401) {
        router.replace("/");
        return;
      }
      if (
        e instanceof ApiError &&
        e.status === 409 &&
        e.message === "gmail_reconnect"
      ) {
        setNeedsReconnect(true);
        return;
      }
      if (e instanceof ApiError && e.status === 403) {
        setMessage(e.message); // demo: a heads-up, not an error
        return;
      }
      setError(e instanceof Error ? e.message : "Something went wrong");
    },
    [router],
  );

  const refresh = useCallback(async () => {
    try {
      const [e, a, s, u, i] = await Promise.all([
        api.emails(),
        api.applications(),
        api.stats(),
        api.upcoming(),
        api.insights(),
      ]);
      setEmails(e);
      setApps(a);
      setStats(s);
      setUpcoming(u);
      setInsights(i);
    } catch (err) {
      handleError(err);
    }
  }, [handleError]);

  // Upcoming + Insights depend on the tracker, so refresh them after changes.
  const refreshSide = useCallback(async () => {
    try {
      const [u, i] = await Promise.all([api.upcoming(), api.insights()]);
      setUpcoming(u);
      setInsights(i);
    } catch {
      // non-critical
    }
  }, []);

  useEffect(() => {
    api
      .me()
      .then(async (u) => {
        setUser(u);
        setNeedsReconnect(u.gmail_needs_reconnect);
        const s = await api.settings();
        setSettings(s);
        if (!s.name || !s.has_resume) setShowSettings(true);
        return refresh();
      })
      .catch(handleError);
  }, [refresh, handleError]);

  const run = async (fn: () => Promise<void>) => {
    setError(null);
    setMessage(null);
    try {
      await fn();
    } catch (err) {
      handleError(err);
    }
  };

  const sync = () =>
    run(async () => {
      setSyncing(true);
      try {
        const r = await api.sync();
        setMessage(
          r.new === 0
            ? "No new emails since the last sync."
            : `${r.new} new email${r.new === 1 ? "" : "s"}: ${r.skipped} skipped for free, ${r.ai_checked} checked by AI · ${r.job_related} job-related · ${r.applications_touched} application${r.applications_touched === 1 ? "" : "s"} updated`,
        );
        await refresh();
      } finally {
        setSyncing(false);
      }
    });

  const runFollowups = () =>
    run(async () => {
      setRunning(true);
      try {
        const r = await api.runFollowups();
        const parts = [
          r.drafted && `${r.drafted} drafted`,
          r.sent && `${r.sent} sent`,
          r.needs_contact && `${r.needs_contact} need a contact email`,
          r.failed && `${r.failed} failed`,
        ].filter(Boolean);
        setMessage(
          r.due === 0
            ? "No follow-ups due right now."
            : `Follow-ups: ${parts.join(" · ")}`,
        );
        await refresh();
      } finally {
        setRunning(false);
      }
    });

  const replaceApp = (updated: Application) =>
    setApps((prev) => prev.map((a) => (a.id === updated.id ? updated : a)));

  // Optimistic: move the card instantly (so drag-and-drop feels smooth), then
  // sync with the server and put it back if the save fails.
  const changeStatus = (id: number, status: string) => {
    const previous = apps.find((a) => a.id === id);
    if (!previous || previous.status === status) return;
    setApps((prev) => prev.map((a) => (a.id === id ? { ...a, status } : a)));
    return run(async () => {
      try {
        replaceApp(await api.setStatus(id, status));
        setStats(await api.stats());
        refreshSide();
      } catch (err) {
        replaceApp(previous);
        throw err;
      }
    });
  };

  const followUp = (id: number) =>
    run(async () => {
      const updated = await api.followUpNow(id);
      replaceApp(updated);
      refreshSide();
      if (updated.followup_note)
        setMessage(`${updated.company}: ${updated.followup_note}`);
    });

  const updateApp = (
    id: number,
    patch: {
      contact_email?: string;
      job_description?: string;
      source?: string;
    },
  ) => run(async () => replaceApp(await api.updateApplication(id, patch)));

  // Spot follow-ups you've just sent from Gmail as soon as you come back to
  // this tab, and every minute while one is waiting as a draft.
  const lastCheck = useRef(0);
  const checkSent = useCallback(async () => {
    if (Date.now() - lastCheck.current < 15_000) return;
    lastCheck.current = Date.now();
    try {
      const { moved } = await api.checkFollowups();
      if (moved > 0) {
        await refresh();
        setMessage(
          `${moved} application${moved === 1 ? "" : "s"} moved to Followed up.`,
        );
      }
    } catch {
      // Background check: stay quiet on errors.
    }
  }, [refresh]);
  useEffect(() => {
    const onVisible = () =>
      document.visibilityState === "visible" && checkSent();
    window.addEventListener("focus", onVisible);
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      window.removeEventListener("focus", onVisible);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [checkSent]);
  const hasDrafts = apps.some((a) => a.followup_status === "drafted");
  useEffect(() => {
    if (!hasDrafts) return;
    const t = window.setInterval(checkSent, 60_000);
    return () => window.clearInterval(t);
  }, [hasDrafts, checkSent]);

  const removeApp = (id: number) =>
    run(async () => {
      await api.deleteApplication(id);
      setApps((prev) => prev.filter((a) => a.id !== id));
      setStats(await api.stats());
      refreshSide();
    });

  const addApp = async (app: NewApplication) => {
    setError(null);
    try {
      const created = await api.addApplication(app);
      setApps((prev) => [created, ...prev]);
      setStats(await api.stats());
      refreshSide();
    } catch (err) {
      handleError(err);
      throw err;
    }
  };

  const saveSettings = (patch: Parameters<typeof api.updateSettings>[0]) =>
    run(async () => {
      const s = await api.updateSettings(patch);
      setSettings(s);
      setUser((u) => (u ? { ...u, name: s.name } : u));
      await refresh(); // follow-up due dates depend on the setting
    });

  const uploadResume = (file: File) =>
    run(async () => {
      setSettings(await api.uploadResume(file));
      setMessage("Resume uploaded.");
    });

  const markDone = (eventId: number) =>
    run(async () => {
      setUpcoming((prev) => prev.filter((i) => i.event_id !== eventId)); // feels instant
      await api.setEventDone(eventId);
    });

  const addEvent = async (e: NewEvent) => {
    setError(null);
    try {
      await api.addEvent(e);
      setUpcoming(await api.upcoming());
    } catch (err) {
      handleError(err);
      throw err;
    }
  };

  const rescanDates = () =>
    run(async () => {
      const r = await api.rescanDates();
      setMessage(
        r.checked === 0
          ? "No older interview or assessment emails to scan."
          : `Scanned ${r.checked} emails, found ${r.found} date${r.found === 1 ? "" : "s"}.`,
      );
      setUpcoming(await api.upcoming());
    });

  const recheckSkipped = () =>
    run(async () => {
      const r = await api.recheckSkipped();
      setMessage(
        r.removed
          ? `${r.removed} skipped email${r.removed === 1 ? "" : "s"} will be checked again on the next sync.`
          : "No skipped emails to re-check.",
      );
    });

  const deleteAccount = async () => {
    if (
      !window.confirm(
        "Delete your JobPilot account? This removes all your applications, emails, events and your resume, and disconnects Gmail.",
      )
    )
      return;
    if (!window.confirm("Are you sure? This can't be undone.")) return;
    try {
      await api.deleteAccount();
      router.replace("/?deleted=1");
    } catch (err) {
      handleError(err);
    }
  };

  const logout = async () => {
    await api.logout().catch(() => undefined);
    router.replace("/");
  };

  if (!user || !settings) {
    return (
      <main className="flex min-h-screen items-center justify-center">
        <Backdrop subtle />
        {error ? (
          <p className="rounded-xl bg-red-50 p-4 text-sm text-red-700">
            {error}
          </p>
        ) : (
          <motion.div
            className="h-8 w-8 rounded-full border-2 border-indigo-200 border-t-indigo-600"
            animate={{ rotate: 360 }}
            transition={{ repeat: Infinity, duration: 0.8, ease: "linear" }}
            aria-label="Loading"
          />
        )}
      </main>
    );
  }

  const dueCount = apps.filter(
    (a) =>
      a.followup_due_at &&
      new Date(a.followup_due_at) <= new Date() &&
      (a.followup_status ?? "none") === "none",
  ).length;
  const weekAhead = Date.now() + 7 * 864e5;
  const interviewsSoon = upcoming.filter(
    (i) =>
      i.kind === "interview" &&
      !i.overdue &&
      new Date(i.starts_at).getTime() <= weekAhead,
  ).length;
  const deadlinesSoon = upcoming.filter(
    (i) =>
      (i.kind === "assessment" || i.kind === "deadline") &&
      new Date(i.starts_at).getTime() <= weekAhead,
  ).length;
  const hour = new Date().getHours();
  const greeting =
    hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening";
  const firstName = user.name?.split(" ")[0];
  const summary = [
    interviewsSoon &&
      `${interviewsSoon} interview${interviewsSoon === 1 ? "" : "s"} this week`,
    deadlinesSoon &&
      `${deadlinesSoon} deadline${deadlinesSoon === 1 ? "" : "s"} coming up`,
    dueCount && `${dueCount} follow-up${dueCount === 1 ? "" : "s"} due`,
  ].filter(Boolean) as string[];

  return (
    <MotionConfig reducedMotion="user">
      <Backdrop subtle />

      <nav className="sticky top-0 z-30 border-b border-slate-200/70 bg-white/70 backdrop-blur-xl">
        <div className="mx-auto flex max-w-screen-2xl items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <Logo size={26} compact />
          <div className="flex items-center gap-1 sm:gap-2">
            <motion.button
              whileTap={{ scale: 0.96 }}
              onClick={sync}
              disabled={syncing}
              className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-3.5 py-2 text-sm font-medium text-white shadow-md shadow-indigo-500/25 transition-colors hover:bg-indigo-500 disabled:opacity-70"
            >
              <motion.span
                animate={syncing ? { rotate: 360 } : { rotate: 0 }}
                transition={
                  syncing
                    ? { repeat: Infinity, duration: 0.9, ease: "linear" }
                    : { duration: 0 }
                }
                className="inline-flex"
              >
                <NavIcon d="M21 12a9 9 0 0 1-15.5 6.2M3 12a9 9 0 0 1 15.5-6.2M18 2v4h-4M6 22v-4h4" />
              </motion.span>
              <span className="hidden sm:inline">
                {syncing ? "Syncing…" : "Sync inbox"}
              </span>
            </motion.button>
            <motion.button
              whileTap={{ scale: 0.96 }}
              onClick={runFollowups}
              disabled={running}
              className="relative inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white/80 px-3.5 py-2 text-sm font-medium text-slate-700 transition-colors hover:border-indigo-300 hover:text-indigo-700 disabled:opacity-60"
            >
              <NavIcon d="M22 2 11 13M22 2l-7 20-4-9-9-4z" />
              <span className="hidden sm:inline">
                {running ? "Following up…" : "Run follow-ups"}
              </span>
              {dueCount > 0 && !running && (
                <motion.span
                  initial={{ scale: 0 }}
                  animate={{ scale: 1 }}
                  className="absolute -right-1.5 -top-1.5 flex h-5 min-w-5 items-center justify-center rounded-full bg-rose-500 px-1 text-[10px] font-bold text-white"
                >
                  {dueCount}
                </motion.span>
              )}
            </motion.button>
            <button
              onClick={() => setShowSettings(!showSettings)}
              aria-label="Settings"
              aria-pressed={showSettings}
              className={`rounded-xl p-2 transition-colors hover:bg-slate-100 ${showSettings ? "bg-slate-100 text-indigo-700" : "text-slate-600"}`}
            >
              <motion.span
                animate={{ rotate: showSettings ? 90 : 0 }}
                className="inline-flex"
              >
                <NavIcon d="M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z" />
              </motion.span>
            </button>
            <ThemeToggle />
            <button
              onClick={logout}
              aria-label={user.is_demo ? "Exit demo" : "Log out"}
              title={user.is_demo ? "Exit demo" : "Log out"}
              className="inline-flex items-center gap-1.5 rounded-xl p-2 text-sm text-slate-600 transition-colors hover:bg-slate-100"
            >
              <NavIcon d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9" />
              <span className="hidden lg:inline">
                {user.is_demo ? "Exit demo" : "Log out"}
              </span>
            </button>
          </div>
        </div>
      </nav>

      <motion.main
        initial="hidden"
        animate="show"
        variants={{
          hidden: {},
          show: { transition: { staggerChildren: 0.07 } },
        }}
        className="mx-auto max-w-screen-2xl space-y-7 px-4 py-8 sm:px-6"
      >
        <motion.header variants={RISE}>
          <h1 className="text-3xl font-bold tracking-tight text-slate-900 sm:text-4xl">
            {greeting}
            {firstName && (
              <>
                ,{" "}
                <span className="bg-linear-to-r from-indigo-600 via-violet-600 to-sky-500 bg-clip-text text-transparent">
                  {firstName}
                </span>
              </>
            )}
          </h1>
          <p className="mt-2 flex flex-wrap items-center gap-2 text-sm text-slate-600">
            {summary.length ? (
              summary.map((t) => (
                <span
                  key={t}
                  className="rounded-full border border-slate-200 bg-white/70 px-3 py-1 backdrop-blur"
                >
                  {t}
                </span>
              ))
            ) : (
              <span>All caught up. Nothing due this week.</span>
            )}
            <span className="text-slate-400">
              {user.is_demo
                ? "· Demo account with sample data"
                : `· ${user.email}`}
            </span>
          </p>
        </motion.header>

        {user.is_demo && (
          <motion.div variants={RISE}>
            <Banner
              tone="indigo"
              icon="M12 2l2.4 7.4H22l-6.2 4.5 2.4 7.4L12 16.8l-6.2 4.5 2.4-7.4L2 9.4h7.6z"
              title="You're exploring a demo."
              action={
                <a href="https://github.com/Clixbait/JobPilot">See the code</a>
              }
            >
              Everything here is made-up sample data, so drag cards around, open
              applications and change settings as much as you like. Syncing,
              reply drafts and follow-ups need a real Gmail account, so
              they&apos;re switched off. This demo account is deleted after a
              day.
            </Banner>
          </motion.div>
        )}

        {needsReconnect && (
          <Banner
            tone="amber"
            icon="M12 9v4M12 17h.01M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"
            title="Your Gmail connection has expired."
            action={<a href={api.loginUrl}>Reconnect Gmail</a>}
          >
            While JobPilot is in Google&apos;s testing mode, Google signs
            everyone out after 7 days. Reconnect to keep syncing and following
            up.
          </Banner>
        )}

        <AnimatePresence>
          {(message || error) && (
            <motion.div
              key={error ?? message}
              initial={{ opacity: 0, y: -8, height: 0 }}
              animate={{ opacity: 1, y: 0, height: "auto" }}
              exit={{ opacity: 0, height: 0 }}
              className="overflow-hidden"
            >
              <div
                className={`flex items-start gap-3 rounded-xl border p-3 text-sm ${
                  error
                    ? "border-red-200 bg-red-50 text-red-700"
                    : "border-emerald-200 bg-emerald-50 text-emerald-800"
                }`}
              >
                <NavIcon
                  d={
                    error
                      ? "M12 8v4M12 16h.01M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0z"
                      : "M20 6 9 17l-5-5"
                  }
                />
                <p className="flex-1">{error ?? message}</p>
                <button
                  onClick={() => {
                    setError(null);
                    setMessage(null);
                  }}
                  aria-label="Dismiss"
                  className="opacity-60 hover:opacity-100"
                >
                  ✕
                </button>
              </div>
            </motion.div>
          )}
        </AnimatePresence>

        <AnimatePresence initial={false}>
          {showSettings && (
            <motion.div
              key="settings"
              initial={{ opacity: 0, height: 0 }}
              animate={{ opacity: 1, height: "auto" }}
              exit={{ opacity: 0, height: 0 }}
              transition={{ type: "spring", stiffness: 200, damping: 26 }}
              className="overflow-hidden"
            >
              <SettingsPanel
                settings={settings}
                onSave={saveSettings}
                onUpload={uploadResume}
                onRecheck={recheckSkipped}
                onDeleteAccount={deleteAccount}
              />
            </motion.div>
          )}
        </AnimatePresence>

        <motion.div variants={RISE}>
          <StatsBar stats={stats} />
        </motion.div>

        <motion.section variants={RISE}>
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-xl font-bold tracking-tight text-slate-900">
              Application tracker
            </h2>
            {!showAdd && (
              <motion.button
                whileHover={{ y: -1 }}
                whileTap={{ scale: 0.97 }}
                onClick={() => setShowAdd(true)}
                className="inline-flex items-center gap-1.5 rounded-xl border border-indigo-200 bg-white/80 px-3 py-1.5 text-sm font-medium text-indigo-700 transition-colors hover:bg-indigo-50"
              >
                <span aria-hidden="true">+</span> Add application
              </motion.button>
            )}
          </div>
          {showAdd && (
            <div className="mb-4">
              <AddApplication
                onAdd={addApp}
                onClose={() => setShowAdd(false)}
              />
            </div>
          )}
          <Tracker
            apps={apps}
            emails={emails}
            openId={openAppId}
            onOpenIdChange={setOpenAppId}
            onStatusChange={changeStatus}
            onUpdate={updateApp}
            onFollowUp={followUp}
            onDelete={removeApp}
          />
        </motion.section>

        <motion.div variants={RISE} className="grid gap-6 xl:grid-cols-3">
          <Upcoming
            items={upcoming}
            apps={apps}
            onOpenApp={setOpenAppId}
            onDone={markDone}
            onAdd={addEvent}
            onRescan={rescanDates}
            onRunFollowups={runFollowups}
          />
          <div className="xl:col-span-2">
            <Insights data={insights} />
          </div>
        </motion.div>
      </motion.main>
    </MotionConfig>
  );
}

const RISE: Variants = {
  hidden: { opacity: 0, y: 16 },
  show: {
    opacity: 1,
    y: 0,
    transition: { type: "spring", stiffness: 130, damping: 20 },
  },
};

function NavIcon({ d }: { d: string }) {
  return (
    <svg
      width="18"
      height="18"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      className="shrink-0"
    >
      <path d={d} />
    </svg>
  );
}

const TONES = {
  indigo: {
    box: "border-indigo-200 bg-indigo-50/80",
    icon: "bg-indigo-100 text-indigo-700",
    text: "text-indigo-900",
    btn: "bg-indigo-600 hover:bg-indigo-500",
  },
  amber: {
    box: "border-amber-300 bg-amber-50/80",
    icon: "bg-amber-100 text-amber-700",
    text: "text-amber-900",
    btn: "bg-amber-600 hover:bg-amber-500",
  },
};

function Banner({
  tone,
  icon,
  title,
  action,
  children,
}: {
  tone: keyof typeof TONES;
  icon: string;
  title: string;
  action: React.ReactElement<{ href?: string; children?: React.ReactNode }>;
  children: React.ReactNode;
}) {
  const t = TONES[tone];
  return (
    <div
      className={`flex flex-col gap-4 rounded-2xl border p-4 backdrop-blur sm:flex-row sm:items-center ${t.box}`}
    >
      <span
        className={`hidden h-10 w-10 shrink-0 items-center justify-center rounded-xl sm:inline-flex ${t.icon}`}
      >
        <NavIcon d={icon} />
      </span>
      <p className={`flex-1 text-sm leading-relaxed ${t.text}`}>
        <strong>{title}</strong> {children}
      </p>
      <a
        href={action.props.href}
        className={`rounded-xl px-4 py-2 text-center text-sm font-medium text-white shadow-sm transition-colors ${t.btn}`}
      >
        {action.props.children}
      </a>
    </div>
  );
}
