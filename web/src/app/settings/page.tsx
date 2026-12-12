"use client";

import Link from "next/link";
import { LoadingState, ErrorState } from "@/components/ui";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { PreferencesForm } from "@/components/PreferencesForm";
import {
  ApiError,
  getMe,
  getOnboardingMetadata,
  getPreferences,
  OnboardingMetadata,
  Preferences,
  savePreferences,
} from "@/lib/api";

export default function SettingsPage() {
  const router = useRouter();
  const [loadError, setLoadError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const retry = () => { setLoadError(""); setLoading(true); setAttempt(n => n + 1); };
  const [metadata, setMetadata] = useState<OnboardingMetadata | null>(null);
  const [initial, setInitial] = useState<Preferences | null>(null);
  const [savedNotice, setSavedNotice] = useState(false);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    Promise.all([getMe(), getOnboardingMetadata(), getPreferences()])
      .then(([, meta, prefs]) => {
        if (!active) return;
        setMetadata(meta);
        setInitial(prefs);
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

  if (loading || !metadata || !initial) {
    return (
      <main id="main-content" tabIndex={-1} className="flex min-h-[55vh] items-center justify-center">
        <LoadingState label="Loading settings..." />
      </main>
    );
  }

  return (
    <main id="main-content" tabIndex={-1} className="mx-auto max-w-3xl px-6 py-12">
      <div className="mb-4">
        <Link href="/app" className="text-sm font-medium text-indigo-600 hover:underline">
          ← Back to dashboard
        </Link>
      </div>
      <div className="rounded-2xl border border-slate-200 bg-white p-8 shadow-sm">
        <h1 className="text-2xl font-bold text-slate-900">Search Preferences</h1>
        <p className="mt-1 text-sm text-slate-600">
          Edit your skills, target roles, locations, and minimum monthly stipend.
        </p>

        {savedNotice && (
          <div
            role="status"
            className="mt-4 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800"
          >
            Preferences saved.
          </div>
        )}

        <div className="mt-8">
          <PreferencesForm
            metadata={metadata}
            initial={initial}
            submitLabel="Save preferences"
            onSubmit={async (payload) => {
              const updated = await savePreferences(payload);
              setInitial(updated);
              setSavedNotice(true);
            }}
          />
        </div>
      </div>
    </main>
  );
}
