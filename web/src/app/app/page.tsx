"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { getMe, getPreferences, logout, Preferences, UserProfile } from "@/lib/api";

export default function AppShellPage() {
  const router = useRouter();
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
      .catch(() => {
        if (active) {
          router.replace("/login");
        }
      });
    return () => {
      active = false;
    };
  }, [router]);

  async function handleSignOut() {
    await logout();
    router.push("/login");
  }

  if (loading || !user || !prefs) {
    return (
      <main className="flex min-h-screen items-center justify-center">
        <p className="text-sm text-slate-500">Checking session...</p>
      </main>
    );
  }

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-5xl items-center justify-between px-6 py-4">
          <div className="flex items-center gap-3">
            <span className="text-lg font-bold text-slate-900">JobCopilot</span>
            <span className="rounded-full bg-indigo-50 px-2.5 py-0.5 text-xs font-medium text-indigo-700">
              Internships
            </span>
          </div>
          <div className="flex items-center gap-4">
            <Link
              href="/resumes"
              className="text-sm font-medium text-slate-700 hover:text-indigo-600"
            >
              Resumes
            </Link>
            <Link
              href="/internships"
              className="text-sm font-medium text-slate-700 hover:text-indigo-600"
            >
              Internships
            </Link>
            <Link
              href="/tracker"
              className="text-sm font-medium text-slate-700 hover:text-indigo-600"
            >
              Application tracker
            </Link>
            <Link
              href="/settings"
              className="text-sm font-medium text-slate-700 hover:text-indigo-600"
            >
              Settings
            </Link>
            <span className="text-sm text-slate-600">{user.email}</span>
            <button
              onClick={handleSignOut}
              className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              Sign out
            </button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-5xl px-6 py-10">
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
