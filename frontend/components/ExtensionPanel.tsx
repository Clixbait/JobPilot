"use client";

import { AnimatePresence, motion } from "motion/react";
import { useEffect, useState } from "react";
import { api, ApiError, type ApiToken } from "@/lib/api";

const when = (iso: string | null) =>
  iso ? new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" }) : "never";

/** Settings → Browser extension: download it, create a token, revoke tokens. */
export default function ExtensionPanel() {
  const [tokens, setTokens] = useState<ApiToken[] | null>(null);
  const [fresh, setFresh] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.listTokens().then(setTokens).catch(() => setTokens([]));
  }, []);

  const create = async () => {
    setBusy(true);
    setError(null);
    try {
      const browser = /Edg\//.test(navigator.userAgent) ? "Edge" : /Brave/.test(navigator.userAgent) ? "Brave" : "Chrome";
      const { token, ...row } = await api.createToken(`${browser} extension`);
      setFresh(token);
      setCopied(false);
      setTokens((t) => [row, ...(t ?? [])]);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Couldn't create a token");
    } finally {
      setBusy(false);
    }
  };

  const revoke = async (id: number) => {
    if (!confirm("Revoke this token? The extension using it will stop working until you connect a new one.")) return;
    await api.revokeToken(id);
    setTokens((t) => (t ?? []).filter((x) => x.id !== id));
    setFresh(null);
  };

  const copy = async () => {
    if (!fresh) return;
    await navigator.clipboard.writeText(fresh);
    setCopied(true);
  };

  return (
    <div className="space-y-4 lg:col-span-2">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 className="font-semibold text-slate-900">Browser extension</h3>
          <p className="mt-1 max-w-2xl text-sm text-slate-600">
            Save the job you&apos;re looking at on Seek, LinkedIn, Indeed or any careers site to your board in one click,
            with the job link and description attached.
          </p>
        </div>
        <a
          href="/jobpilot-extension.zip"
          download
          className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white/80 px-3.5 py-2 text-sm font-medium text-slate-700 hover:border-indigo-300 hover:text-indigo-700"
        >
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M12 3v12M7 10l5 5 5-5M5 21h14" />
          </svg>
          Download extension
        </a>
      </div>

      <ol className="grid gap-2 text-sm text-slate-600 sm:grid-cols-3">
        {[
          <>
            Download and unzip it. In Chrome open <code className="rounded bg-slate-100 px-1">chrome://extensions</code>,
            turn on <strong>Developer mode</strong>, click <strong>Load unpacked</strong> and pick the folder.
          </>,
          <>
            Click <strong>Create token</strong> below and copy it. You&apos;ll only see it once.
          </>,
          <>
            Click the JobPilot icon in your toolbar, open its settings, paste the token and hit <strong>Connect</strong>.
          </>,
        ].map((step, i) => (
          <li key={i} className="flex gap-2.5 rounded-xl border border-slate-200/80 bg-white/60 p-3">
            <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-indigo-100 text-xs font-bold text-indigo-700">
              {i + 1}
            </span>
            <span>{step}</span>
          </li>
        ))}
      </ol>

      <AnimatePresence>
        {fresh && (
          <motion.div
            initial={{ opacity: 0, y: -6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0 }}
            className="rounded-xl border border-emerald-200 bg-emerald-50 p-3"
          >
            <p className="text-sm font-medium text-emerald-800">Your new token. Copy it now: it won&apos;t be shown again.</p>
            <div className="mt-2 flex gap-2">
              <code className="min-w-0 flex-1 truncate rounded-lg border border-emerald-200 bg-white px-3 py-2 font-mono text-xs text-slate-800">
                {fresh}
              </code>
              <button
                onClick={copy}
                className="rounded-lg bg-emerald-600 px-3 py-2 text-sm font-medium text-white hover:bg-emerald-500"
              >
                {copied ? "Copied ✓" : "Copy"}
              </button>
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      <div className="flex flex-wrap items-center gap-3">
        <button
          onClick={create}
          disabled={busy}
          className="rounded-xl bg-indigo-600 px-4 py-2 text-sm font-medium text-white shadow-md shadow-indigo-500/20 hover:bg-indigo-500 disabled:opacity-60"
        >
          {busy ? "Creating…" : "Create token"}
        </button>
        <span className="text-xs text-slate-500">
          Tokens can only add and look up applications: they can&apos;t read your email or send anything.
        </span>
      </div>
      {error && <p className="text-sm text-red-700">{error}</p>}

      {tokens && tokens.length > 0 && (
        <ul className="divide-y divide-slate-200/80 rounded-xl border border-slate-200/80 bg-white/60">
          {tokens.map((t) => (
            <li key={t.id} className="flex flex-wrap items-center gap-3 px-3 py-2.5 text-sm">
              <span className="font-medium text-slate-800">{t.name}</span>
              <code className="rounded bg-slate-100 px-1.5 text-xs text-slate-500">{t.prefix}…</code>
              <span className="text-xs text-slate-500">
                created {when(t.created_at)} · last used {when(t.last_used_at)}
              </span>
              <button onClick={() => revoke(t.id)} className="ml-auto text-xs font-medium text-slate-500 hover:text-rose-600">
                Revoke
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
