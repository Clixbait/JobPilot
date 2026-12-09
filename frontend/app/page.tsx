"use client";

import { useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense } from "react";
import { api } from "@/lib/api";
import Logo from "@/components/Logo";

function Landing() {
  const router = useRouter();
  const params = useSearchParams();
  const [checking, setChecking] = useState(true);
  const [startingDemo, setStartingDemo] = useState(false);
  const [demoError, setDemoError] = useState<string | null>(null);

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

  useEffect(() => {
    api
      .me()
      .then(() => router.replace("/dashboard"))
      .catch(() => setChecking(false));
  }, [router]);

  return (
    <main className="mx-auto flex min-h-screen max-w-3xl flex-col justify-center px-6">
      <Logo size={28} />
      <h1 className="mt-3 text-4xl font-bold tracking-tight sm:text-5xl">
        Your job search inbox, on autopilot.
      </h1>
      <p className="mt-4 text-lg text-slate-600">
        JobPilot reads your recruiter emails, sorts them into interviews,
        assessments, offers and rejections, keeps your application tracker up to
        date, and drafts replies for you to approve.
      </p>

      <ul className="mt-6 space-y-2 text-slate-700">
        <li>• Automatic application tracker from your inbox</li>
        <li>• AI reply drafts saved straight to Gmail, never auto-sent</li>
        <li>• Tokens encrypted at rest, phishing-style emails flagged</li>
      </ul>

      {params.get("error") && (
        <p className="mt-6 rounded-lg bg-red-50 p-3 text-sm text-red-700">
          {params.get("error") === "not_invited"
            ? "JobPilot is invite-only for now, and that Google account isn't on the list. Ask Chris for an invite."
            : "Google sign-in was cancelled. Try again when you're ready."}
        </p>
      )}
      {params.get("deleted") && (
        <p className="mt-6 rounded-lg bg-emerald-50 p-3 text-sm text-emerald-700">
          Your account and all its data have been deleted, and Gmail access has
          been revoked.
        </p>
      )}

      <div className="mt-8">
        <div className="flex flex-wrap gap-3">
          <a
            href={api.loginUrl}
            className={`inline-flex items-center rounded-lg bg-indigo-600 px-5 py-3 font-medium text-white shadow hover:bg-indigo-500 ${
              checking ? "pointer-events-none opacity-60" : ""
            }`}
          >
            {checking ? "Checking session…" : "Connect Gmail"}
          </a>
          <button
            onClick={tryDemo}
            disabled={checking || startingDemo}
            className="inline-flex items-center rounded-lg border border-indigo-200 bg-white px-5 py-3 font-medium text-indigo-700 hover:bg-indigo-50 disabled:opacity-60"
          >
            {startingDemo ? "Loading demo…" : "Try the demo"}
          </button>
        </div>
        {demoError && <p className="mt-3 text-sm text-red-700">{demoError}</p>}
        <p className="mt-3 text-xs text-slate-500">
          Connecting Gmail is invite-only for now; Google will show an
          &quot;unverified app&quot; screen, which is expected while JobPilot is
          in testing. The demo needs no account: it loads sample data so you can
          try everything.
        </p>
      </div>

      <footer className="mt-16 flex gap-4 text-xs text-slate-500">
        <a href="/privacy" className="hover:text-slate-800">
          Privacy
        </a>
        <a href="/terms" className="hover:text-slate-800">
          Terms
        </a>
        <a
          href="https://github.com/Clixbait/JobPilot"
          className="hover:text-slate-800"
        >
          GitHub
        </a>
      </footer>
    </main>
  );
}

export default function Page() {
  return (
    <Suspense>
      <Landing />
    </Suspense>
  );
}
