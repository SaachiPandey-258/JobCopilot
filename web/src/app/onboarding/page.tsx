"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { PreferencesForm } from "@/components/PreferencesForm";
import {
  getMe,
  getOnboardingMetadata,
  getPreferences,
  OnboardingMetadata,
  Preferences,
  savePreferences,
} from "@/lib/api";

export default function OnboardingPage() {
  const router = useRouter();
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
      .catch(() => {
        if (active) router.replace("/login");
      });
    return () => {
      active = false;
    };
  }, [router]);

  if (loading || !metadata || !initial) {
    return (
      <main className="flex min-h-screen items-center justify-center">
        <p className="text-sm text-slate-500">Loading onboarding...</p>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-3xl px-6 py-12">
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
