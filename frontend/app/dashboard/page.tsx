"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Inbox from "@/components/Inbox";
import StatsBar from "@/components/StatsBar";
import Tracker from "@/components/Tracker";
import { api, ApiError, type Application, type Email, type Stats, type User } from "@/lib/api";

export default function Dashboard() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [emails, setEmails] = useState<Email[]>([]);
  const [apps, setApps] = useState<Application[]>([]);
  const [stats, setStats] = useState<Stats | null>(null);
  const [syncing, setSyncing] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [nameInput, setNameInput] = useState("");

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
      .then((u) => {
        setUser(u);
        return refresh();
      })
      .catch(handleError);
  }, [refresh, handleError]);

  const sync = async () => {
    setSyncing(true);
    setError(null);
    setMessage(null);
    try {
      const r = await api.sync();
      setMessage(
        `Scanned ${r.fetched} emails · ${r.new} new · ${r.job_related} job-related · ${r.applications_touched} applications updated`,
      );
      await refresh();
    } catch (err) {
      handleError(err);
    } finally {
      setSyncing(false);
    }
  };

  const draft = async (id: number, instructions: string) => {
    setError(null);
    try {
      const updated = await api.draft(id, instructions || undefined);
      setEmails((prev) => prev.map((e) => (e.id === id ? updated : e)));
    } catch (err) {
      handleError(err);
    }
  };

  const changeStatus = async (id: number, status: string) => {
    try {
      const updated = await api.setStatus(id, status);
      setApps((prev) => prev.map((a) => (a.id === id ? updated : a)));
      setStats(await api.stats());
    } catch (err) {
      handleError(err);
    }
  };

  const saveName = async () => {
    if (!nameInput.trim()) return;
    try {
      setUser(await api.setName(nameInput.trim()));
    } catch (err) {
      handleError(err);
    }
  };

  const logout = async () => {
    await api.logout().catch(() => undefined);
    router.replace("/");
  };

  if (!user) {
    return <main className="p-10 text-slate-500">{error ?? "Loading…"}</main>;
  }

  return (
    <main className="mx-auto max-w-7xl space-y-8 px-4 py-8 sm:px-6">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <p className="text-sm font-semibold tracking-wide text-indigo-600">JOBPILOT</p>
          <h1 className="text-2xl font-bold">Hey{user.name ? `, ${user.name.split(" ")[0]}` : ""} 👋</h1>
          <p className="text-sm text-slate-500">{user.email}</p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={sync}
            disabled={syncing}
            className="rounded-lg bg-indigo-600 px-4 py-2 font-medium text-white shadow hover:bg-indigo-500 disabled:opacity-60"
          >
            {syncing ? "Syncing…" : "Sync inbox"}
          </button>
          <button onClick={logout} className="rounded-lg px-3 py-2 text-sm text-slate-600 hover:bg-slate-100">
            Log out
          </button>
        </div>
      </header>

      {!user.name && (
        <div className="flex flex-col gap-2 rounded-xl border border-amber-200 bg-amber-50 p-4 sm:flex-row sm:items-center">
          <p className="text-sm text-amber-800">Add your name so reply drafts are signed properly.</p>
          <input
            value={nameInput}
            onChange={(e) => setNameInput(e.target.value)}
            placeholder="Your full name"
            className="rounded-lg border border-amber-200 bg-white px-3 py-1.5 text-sm"
          />
          <button onClick={saveName} className="rounded-lg bg-amber-600 px-3 py-1.5 text-sm font-medium text-white">
            Save
          </button>
        </div>
      )}

      {message && <p className="rounded-lg bg-emerald-50 p-3 text-sm text-emerald-700">{message}</p>}
      {error && <p className="rounded-lg bg-red-50 p-3 text-sm text-red-700">{error}</p>}

      <StatsBar stats={stats} />

      <section>
        <h2 className="mb-3 text-lg font-semibold">Application tracker</h2>
        <Tracker apps={apps} onStatusChange={changeStatus} />
      </section>

      <section>
        <h2 className="mb-3 text-lg font-semibold">Job inbox</h2>
        <Inbox emails={emails} onDraft={draft} />
      </section>
    </main>
  );
}
