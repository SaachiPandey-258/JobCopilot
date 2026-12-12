"use client";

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

export default function OnboardingPage() {
  const router = useRouter();
  const [loadError, setLoadError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const retry = () => { setLoadError(""); setLoading(true); setAttempt(n => n + 1); };
  const [metadata, setMetadata] = useState<OnboardingMetadata | null>(null);
  const [initial, setInitial] = useState<Preferences | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    Promise.all([getMe(), getOnboardingMetadata(), getPreferences()])
      .then(([user, meta, prefs]) => {
        if (!active) return;
        if (user.onboarding_completed) {
          router.replace("/app");
          return;
        }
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
        <LoadingState label="Loading onboarding..." />
      </main>
    );
  }

  return (
    <main id="main-content" tabIndex={-1} className="mx-auto max-w-3xl px-6 py-12">
      <div className="rounded-2xl border border-slate-200 bg-white p-8 shadow-sm">
        <span className="rounded-full bg-indigo-50 px-3 py-1 text-xs font-semibold text-indigo-700">
          Step 1 · Preferences
        </span>
        <h1 className="mt-3 text-2xl font-bold text-slate-900">
          Tell JobCopilot what internships you want
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          You can update any of these later in Settings.
        </p>

        <div className="mt-8">
          <PreferencesForm
            metadata={metadata}
            initial={initial}
            submitLabel="Save & continue"
            onSubmit={async (payload) => {
              await savePreferences(payload);
              router.push("/app");
            }}
          />
        </div>
      </div>
    </main>
  );
}
