"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import AddApplication from "@/components/AddApplication";
import Inbox from "@/components/Inbox";
import SettingsPanel from "@/components/SettingsPanel";
import StatsBar from "@/components/StatsBar";
import Tracker from "@/components/Tracker";
import {
  api,
  ApiError,
  type Application,
  type Email,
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
      setError(e instanceof Error ? e.message : "Something went wrong");
    },
    [router],
  );

  const refresh = useCallback(async () => {
    try {
      const [e, a, s] = await Promise.all([api.emails(), api.applications(), api.stats()]);
      setEmails(e);
      setApps(a);
      setStats(s);
    } catch (err) {
      handleError(err);
    }
  }, [handleError]);

  useEffect(() => {
    api
      .me()
      .then(async (u) => {
        setUser(u);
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
          `Scanned ${r.fetched} emails · ${r.new} new · ${r.job_related} job-related · ${r.applications_touched} applications updated`,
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
        setMessage(r.due === 0 ? "No follow-ups due right now." : `Follow-ups: ${parts.join(" · ")}`);
        await refresh();
      } finally {
        setRunning(false);
      }
    });

  const draft = (id: number, instructions: string) =>
    run(async () => {
      const updated = await api.draft(id, instructions || undefined);
      setEmails((prev) => prev.map((e) => (e.id === id ? updated : e)));
    });

  const replaceApp = (updated: Application) => setApps((prev) => prev.map((a) => (a.id === updated.id ? updated : a)));

  const changeStatus = (id: number, status: string) =>
    run(async () => {
      replaceApp(await api.setStatus(id, status));
      setStats(await api.stats());
    });

  const followUp = (id: number) =>
    run(async () => {
      const updated = await api.followUpNow(id);
      replaceApp(updated);
      if (updated.followup_note) setMessage(`${updated.company}: ${updated.followup_note}`);
    });

  const saveContact = (id: number, email: string) =>
    run(async () => replaceApp(await api.updateApplication(id, { contact_email: email })));

  const removeApp = (id: number) =>
    run(async () => {
      await api.deleteApplication(id);
      setApps((prev) => prev.filter((a) => a.id !== id));
      setStats(await api.stats());
    });

  const addApp = async (app: NewApplication) => {
    setError(null);
    try {
      const created = await api.addApplication(app);
      setApps((prev) => [created, ...prev]);
      setStats(await api.stats());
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

  const logout = async () => {
    await api.logout().catch(() => undefined);
    router.replace("/");
  };

  if (!user || !settings) {
    return <main className="p-10 text-slate-500">{error ?? "Loading…"}</main>;
  }

  const dueCount = apps.filter(
    (a) => a.followup_due_at && new Date(a.followup_due_at) <= new Date() && (a.followup_status ?? "none") === "none",
  ).length;

  return (
    <main className="mx-auto max-w-7xl space-y-8 px-4 py-8 sm:px-6">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <p className="text-sm font-semibold tracking-wide text-indigo-600">JOBPILOT</p>
          <h1 className="text-2xl font-bold">Hey{user.name ? `, ${user.name.split(" ")[0]}` : ""} 👋</h1>
          <p className="text-sm text-slate-500">{user.email}</p>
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
            {running ? "Following up…" : `Run follow-ups${dueCount ? ` (${dueCount})` : ""}`}
          </button>
          <button
            onClick={() => setShowSettings(!showSettings)}
            className="rounded-lg px-3 py-2 text-sm text-slate-600 hover:bg-slate-100"
          >
            Settings
          </button>
          <button onClick={logout} className="rounded-lg px-3 py-2 text-sm text-slate-600 hover:bg-slate-100">
            Log out
          </button>
        </div>
      </header>

      {message && <p className="rounded-lg bg-emerald-50 p-3 text-sm text-emerald-700">{message}</p>}
      {error && <p className="rounded-lg bg-red-50 p-3 text-sm text-red-700">{error}</p>}

      {showSettings && <SettingsPanel settings={settings} onSave={saveSettings} onUpload={uploadResume} />}

      <StatsBar stats={stats} />

      <section>
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-lg font-semibold">Application tracker</h2>
          {!showAdd && (
            <button onClick={() => setShowAdd(true)} className="text-sm font-medium text-indigo-600 hover:underline">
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
          onStatusChange={changeStatus}
          onFollowUp={followUp}
          onContact={saveContact}
          onDelete={removeApp}
        />
      </section>

      <section>
        <h2 className="mb-3 text-lg font-semibold">Job inbox</h2>
        <Inbox emails={emails} onDraft={draft} />
      </section>
    </main>
  );
}
