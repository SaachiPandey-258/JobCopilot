"use client";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import JobBrowser from "@/components/JobBrowser";
import { ApiError, getMe } from "@/lib/api";
import { ErrorState, LoadingState } from "@/components/ui";
export default function HomePage() {
  const router = useRouter();
  const [ready, setReady] = useState(false);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let active = true;
    getMe().then(user => {
      if (!active) return;
      if (!user.onboarding_completed) router.replace("/onboarding");
      else setReady(true);
    }).catch(err => {
      if (!active) return;
      if (err instanceof ApiError && err.status === 401) router.replace("/login");
      else setError("We couldn’t load your account.");
    });
    return () => { active = false; };
  }, [router, attempt]);
  if (error) return <main id="main-content" tabIndex={-1}><ErrorState message={error} onRetry={() => { setError(""); setAttempt(n => n + 1); }} /></main>;
  if (!ready) return <main id="main-content" tabIndex={-1}><LoadingState label="Loading your opportunities…" /></main>;
  return <JobBrowser home />;
}
