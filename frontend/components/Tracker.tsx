"use client";

import { AnimatePresence, MotionConfig } from "motion/react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { SOURCE_LABELS, type Application, type Email } from "@/lib/api";
import AppDrawer, { type DrawerHandlers } from "./tracker/AppDrawer";
import Board from "./tracker/Board";
import ListView from "./tracker/ListView";

type View = "board" | "list";
const DEFAULT_COLLAPSED = ["rejected"];

// Light per-browser preferences. Storage can be unavailable (private mode,
// blocked cookies), so every access is wrapped.
function load<T>(key: string, fallback: T): T {
  try {
    const raw = window.localStorage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : fallback;
  } catch {
    return fallback;
  }
}
function save(key: string, value: unknown) {
  try {
    window.localStorage.setItem(key, JSON.stringify(value));
  } catch {}
}

export default function Tracker({
  apps,
  emails,
  openId: openIdProp,
  onOpenIdChange,
  ...handlers
}: {
  apps: Application[];
  emails: Email[];
  /** Optional: let the page open an application's panel (e.g. from Upcoming). */
  openId?: number | null;
  onOpenIdChange?: (id: number | null) => void;
} & DrawerHandlers) {
  const [view, setView] = useState<View>("board");
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set(DEFAULT_COLLAPSED));
  const [source, setSource] = useState("all");
  const [query, setQuery] = useState("");
  const [ownOpenId, setOwnOpenId] = useState<number | null>(null);
  const openId = openIdProp !== undefined ? openIdProp : ownOpenId;
  const setOpenId = useCallback(
    (id: number | null) => (onOpenIdChange ? onOpenIdChange(id) : setOwnOpenId(id)),
    [onOpenIdChange],
  );
  const searchRef = useRef<HTMLInputElement>(null);

  // Restore preferences after mount (avoids a server/client mismatch).
  useEffect(() => {
    setView(load<View>("jp.view", "board"));
    setCollapsed(new Set(load<string[]>("jp.collapsed", DEFAULT_COLLAPSED)));
  }, []);

  // "/" jumps to search.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const typing = (e.target as HTMLElement)?.closest?.("input, textarea, select, [contenteditable]");
      if (e.key === "/" && !typing) {
        e.preventDefault();
        searchRef.current?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const changeView = (v: View) => {
    setView(v);
    save("jp.view", v);
  };
  const toggleColumn = (status: string) =>
    setCollapsed((prev) => {
      const next = new Set(prev);
      if (next.has(status)) next.delete(status);
      else next.add(status);
      save("jp.collapsed", [...next]);
      return next;
    });

  const counts = useMemo(() => {
    const c: Record<string, number> = {};
    for (const a of apps) c[a.source ?? "other"] = (c[a.source ?? "other"] ?? 0) + 1;
    return c;
  }, [apps]);

  const visible = useMemo(() => {
    const q = query.trim().toLowerCase();
    return apps.filter(
      (a) =>
        (source === "all" || (a.source ?? "other") === source) &&
        (!q || `${a.company} ${a.role} ${a.contact_email ?? ""}`.toLowerCase().includes(q)),
    );
  }, [apps, source, query]);

  const openApp = apps.find((a) => a.id === openId) ?? null;
  const close = useCallback(() => setOpenId(null), [setOpenId]);

  return (
    <MotionConfig reducedMotion="user">
      <div className="space-y-3">
        {/* Toolbar */}
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <svg
              viewBox="0 0 20 20"
              className="pointer-events-none absolute left-2.5 top-1/2 z-10 h-4 w-4 -translate-y-1/2 text-slate-400"
              fill="currentColor"
              aria-hidden
            >
              <path d="M8.5 3a5.5 5.5 0 0 1 4.38 8.83l3.65 3.64a1 1 0 0 1-1.42 1.42l-3.64-3.65A5.5 5.5 0 1 1 8.5 3Zm0 2a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7Z" />
            </svg>
            <input
              ref={searchRef}
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search company or role   /"
              aria-label="Search applications"
              className="w-60 rounded-xl border border-slate-200 bg-white/80 py-1.5 pl-8 pr-3 text-sm backdrop-blur transition-shadow focus:shadow-md focus:shadow-indigo-500/10 focus:outline-none focus:ring-2 focus:ring-indigo-300"
            />
          </div>

          <div className="flex flex-wrap gap-1" role="tablist" aria-label="Filter by where you applied">
            {["all", ...Object.keys(SOURCE_LABELS).filter((k) => counts[k])].map((t) => (
              <button
                key={t}
                role="tab"
                aria-selected={source === t}
                onClick={() => setSource(t)}
                className={`rounded-full border px-2.5 py-1 text-xs transition-colors ${
                  source === t
                    ? "border-slate-900 bg-slate-900 text-white"
                    : "border-slate-200 bg-white text-slate-600 hover:bg-slate-50"
                }`}
              >
                {t === "all" ? "All" : SOURCE_LABELS[t]} <span className="opacity-70">{t === "all" ? apps.length : counts[t]}</span>
              </button>
            ))}
          </div>

          <div className="ml-auto inline-flex rounded-lg border border-slate-200 bg-white p-0.5 text-sm" role="group" aria-label="View">
            {(["board", "list"] as View[]).map((v) => (
              <button
                key={v}
                onClick={() => changeView(v)}
                aria-pressed={view === v}
                className={`rounded-md px-3 py-1 capitalize transition-colors ${
                  view === v ? "bg-slate-900 text-white" : "text-slate-600 hover:bg-slate-50"
                }`}
              >
                {v}
              </button>
            ))}
          </div>
        </div>

        {(query || source !== "all") && (
          <p className="text-xs text-slate-500">
            Showing {visible.length} of {apps.length}
            <button
              onClick={() => {
                setQuery("");
                setSource("all");
              }}
              className="ml-2 font-medium text-indigo-600 hover:underline"
            >
              Clear filters
            </button>
          </p>
        )}

        {view === "board" ? (
          <Board
            apps={visible}
            collapsed={collapsed}
            onToggleColumn={toggleColumn}
            onStatusChange={handlers.onStatusChange}
            onOpen={setOpenId}
          />
        ) : (
          <ListView apps={visible} onOpen={setOpenId} onStatusChange={handlers.onStatusChange} />
        )}
      </div>

      <AnimatePresence>
        {openApp && <AppDrawer key="drawer" app={openApp} emails={emails} onClose={close} handlers={handlers} />}
      </AnimatePresence>
    </MotionConfig>
  );
}
