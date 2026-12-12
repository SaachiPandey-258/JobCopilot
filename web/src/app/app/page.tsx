"use client";

import Link from "next/link";
import { LoadingState, ErrorState } from "@/components/ui";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { ApiError, getMe, getPreferences, Preferences, UserProfile } from "@/lib/api";

export default function AppShellPage() {
  const router = useRouter();
  const [loadError, setLoadError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const retry = () => { setLoadError(""); setLoading(true); setAttempt(n => n + 1); };
  const [user, setUser] = useState<UserProfile | null>(null);
  const [prefs, setPrefs] = useState<Preferences | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    getMe()
      .then(async (profile) => {
        if (!active) return;
        if (!profile.onboarding_completed) {
          router.replace("/onboarding");
          return;
        }
        const userPrefs = await getPreferences();
        if (!active) return;
        setUser(profile);
        setPrefs(userPrefs);
        setLoading(false);
      })
      .catch((err) => {
        if (!active) return;
        if (err instanceof ApiError && err.status === 401) router.replace("/login");
        else { setLoadError("We couldn’t load this page. Please try again."); setLoading(false); }
      });
    return () => {
      active = false;
    };
  }, [router, attempt]);

  if (loadError) return <main id="main-content" tabIndex={-1}><ErrorState message={loadError} onRetry={retry} /></main>;

  if (loading || !user || !prefs) {
    return (
      <main id="main-content" tabIndex={-1} className="flex min-h-[55vh] items-center justify-center">
        <LoadingState label="Checking session..." />
      </main>
    );
  }

  return (
    <div className="min-h-[55vh] bg-slate-50">
      <main id="main-content" tabIndex={-1} className="mx-auto max-w-5xl px-6 py-10">
        <div className="rounded-2xl border border-slate-200 bg-white p-8 shadow-sm">
          <div className="flex items-center justify-between">
            <h1 className="text-2xl font-bold text-slate-900">
              Welcome, {user.name}
            </h1>
            <Link
              href="/settings"
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              Edit preferences
            </Link>
          </div>

          <dl className="mt-6 grid gap-4 sm:grid-cols-2">
            <div className="rounded-lg bg-slate-50 p-4">
              <dt className="text-xs font-semibold uppercase text-slate-500">Target roles</dt>
              <dd className="mt-1 text-sm text-slate-900">{prefs.roles.join(", ")}</dd>
            </div>
            <div className="rounded-lg bg-slate-50 p-4">
              <dt className="text-xs font-semibold uppercase text-slate-500">Skills</dt>
              <dd className="mt-1 text-sm text-slate-900">{prefs.skills.join(", ")}</dd>
            </div>
            <div className="rounded-lg bg-slate-50 p-4">
              <dt className="text-xs font-semibold uppercase text-slate-500">Locations</dt>
              <dd className="mt-1 text-sm text-slate-900">
                {prefs.locations.length > 0 ? prefs.locations.join(", ") : "Remote only"}
                {prefs.open_to_remote ? " (Remote OK)" : ""}
              </dd>
            </div>
            <div className="rounded-lg bg-slate-50 p-4">
              <dt className="text-xs font-semibold uppercase text-slate-500">Min stipend</dt>
              <dd className="mt-1 text-sm text-slate-900">
                ₹{prefs.min_stipend_inr_month.toLocaleString("en-IN")}/month
              </dd>
            </div>
          </dl>
        </div>
      </main>
    </div>
  );
}
