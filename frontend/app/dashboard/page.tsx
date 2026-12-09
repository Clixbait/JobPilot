"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import AddApplication from "@/components/AddApplication";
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
    return <main className="p-10 text-slate-500">{error ?? "Loading…"}</main>;
  }

  const dueCount = apps.filter(
    (a) =>
      a.followup_due_at &&
      new Date(a.followup_due_at) <= new Date() &&
      (a.followup_status ?? "none") === "none",
  ).length;

  return (
    <main className="mx-auto max-w-screen-2xl space-y-8 px-4 py-8 sm:px-6">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <Logo size={22} />
          <h1 className="text-2xl font-bold">
            Hey{user.name ? `, ${user.name.split(" ")[0]}` : ""} 👋
          </h1>
          <p className="text-sm text-slate-500">
            {user.is_demo ? "Demo account with sample data" : user.email}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={sync}
            disabled={syncing}
            className="rounded-lg bg-indigo-600 px-4 py-2 font-medium text-white shadow hover:bg-indigo-500 disabled:opacity-60"
          >
            {syncing ? "Syncing…" : "Sync inbox"}
          </button>
          <button
            onClick={runFollowups}
            disabled={running}
            className="rounded-lg border border-indigo-200 bg-white px-4 py-2 font-medium text-indigo-700 hover:bg-indigo-50 disabled:opacity-60"
          >
            {running
              ? "Following up…"
              : `Run follow-ups${dueCount ? ` (${dueCount})` : ""}`}
          </button>
          <button
            onClick={() => setShowSettings(!showSettings)}
            className="rounded-lg px-3 py-2 text-sm text-slate-600 hover:bg-slate-100"
          >
            Settings
          </button>
          <ThemeToggle />
          <button
            onClick={logout}
            className="rounded-lg px-3 py-2 text-sm text-slate-600 hover:bg-slate-100"
          >
            {user.is_demo ? "Exit demo" : "Log out"}
          </button>
        </div>
      </header>

      {user.is_demo && (
        <div className="flex flex-col gap-3 rounded-xl border border-indigo-200 bg-indigo-50 p-4 sm:flex-row sm:items-center">
          <p className="flex-1 text-sm text-indigo-900">
            <strong>You&apos;re exploring a demo.</strong> Everything here is
            made-up sample data, so drag cards around, open applications and
            change settings as much as you like. Syncing, reply drafts and
            follow-ups need a real Gmail account, so they&apos;re switched off.
            This demo account is deleted after a day.
          </p>
          <a
            href="https://github.com/Clixbait/JobPilot"
            className="rounded-lg bg-indigo-600 px-4 py-2 text-center text-sm font-medium text-white hover:bg-indigo-500"
          >
            See the code
          </a>
        </div>
      )}

      {needsReconnect && (
        <div className="flex flex-col gap-3 rounded-xl border border-amber-300 bg-amber-50 p-4 sm:flex-row sm:items-center">
          <p className="flex-1 text-sm text-amber-900">
            <strong>Your Gmail connection has expired.</strong> While JobPilot
            is in Google&apos;s testing mode, Google signs everyone out after 7
            days. Reconnect to keep syncing and following up.
          </p>
          <a
            href={api.loginUrl}
            className="rounded-lg bg-amber-600 px-4 py-2 text-center text-sm font-medium text-white hover:bg-amber-500"
          >
            Reconnect Gmail
          </a>
        </div>
      )}

      {message && (
        <p className="rounded-lg bg-emerald-50 p-3 text-sm text-emerald-700">
          {message}
        </p>
      )}
      {error && (
        <p className="rounded-lg bg-red-50 p-3 text-sm text-red-700">{error}</p>
      )}

      {showSettings && (
        <SettingsPanel
          settings={settings}
          onSave={saveSettings}
          onUpload={uploadResume}
          onRecheck={recheckSkipped}
          onDeleteAccount={deleteAccount}
        />
      )}

      <StatsBar stats={stats} />

      <section>
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-lg font-semibold">Application tracker</h2>
          {!showAdd && (
            <button
              onClick={() => setShowAdd(true)}
              className="text-sm font-medium text-indigo-600 hover:underline"
            >
              + Add application
            </button>
          )}
        </div>
        {showAdd && (
          <div className="mb-4">
            <AddApplication onAdd={addApp} onClose={() => setShowAdd(false)} />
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
      </section>

      <div className="grid gap-6 xl:grid-cols-3">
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
      </div>
    </main>
  );
}
