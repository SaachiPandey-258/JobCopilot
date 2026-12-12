"use client";
import { Button, Input, LoadingState, EmptyState, ErrorState } from "@/components/ui";

import Link from "next/link";
import { InternshipCard } from "@/components/InternshipCard";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  createTrackerCardFromInternship,
  Internship,
  listResumes,
  listInternships,
  listTrackerCards,
  TrackerCard,
  updateInternshipAction,
} from "@/lib/api";
import { JobDetail } from "@/components/JobDetail";

export default function JobBrowser({ home = false }: { home?: boolean }) {
  const [query, setQuery] = useState("");
  const [role, setRole] = useState("");
  const [location, setLocation] = useState("");
  const [stipend, setStipend] = useState("");
  const [remote, setRemote] = useState(false);
  const [preferredOnly, setPreferredOnly] = useState(false);
  const [sort, setSort] = useState("match");
  const [selected, setSelected] = useState<string | null>(null);
  const detailTrigger = useRef<HTMLElement | null>(null);
  useEffect(() => {
    if (!selected) return;
    const trigger = detailTrigger.current;
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => { document.body.style.overflow = previous; trigger?.focus(); };
  }, [selected]);
  const [resourcesError, setResourcesError] = useState("");
  useEffect(() => { setQuery(new URLSearchParams(window.location.search).get("q") || ""); }, []);

  const [loading, setLoading] = useState(true);
  const [postings, setPostings] = useState<Internship[]>([]);
  const [hasResumes, setHasResumes] = useState(false);
  const [trackerCards, setTrackerCards] = useState<TrackerCard[]>([]);
  const [error, setError] = useState("");
  const [savedOnly, setSavedOnly] = useState(false);
  const [includeHidden, setIncludeHidden] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [resourcesLoading, setResourcesLoading] = useState(true);

  const requestId = useRef(0);
  const loadPostings = useCallback(() => {
    const id = ++requestId.current;
    setError("");
    setLoading(true);
    listInternships({ includeHidden: true })
      .then(items => { if (id === requestId.current) setPostings(items); })
      .catch((err: Error) => { if (id === requestId.current) setError(err.message); })
      .finally(() => { if (id === requestId.current) setLoading(false); });
  }, []);

  useEffect(() => {
    loadPostings();
  }, [loadPostings]);

  useEffect(() => {
    Promise.all([listResumes(), listTrackerCards()])
      .then(([resumeItems, cards]) => {
        setHasResumes(resumeItems.length > 0);
        setTrackerCards(cards);
      })
      .catch((err: Error) => setResourcesError(err.message))
      .finally(() => setResourcesLoading(false));
  }, []);

  async function updateAction(
    posting: Internship,
    action: { saved?: boolean; hidden?: boolean; feedback?: "relevant" | "not_relevant" | null },
  ) {
    const previousPostings = postings;
    setBusyId(posting.id);
    setError("");
    setPostings((current) =>
      current.map((item) =>
        item.id === posting.id
          ? {
              ...item,
              ...action,
              tracker_status:
                action.saved === true && !item.tracker_status
                  ? "Saved"
                  : item.tracker_status,
            }
          : item,
      ),
    );
    try {
      await updateInternshipAction(posting.id, action);
      loadPostings();
    } catch (err) {
      setPostings(previousPostings);
      setError((err as Error).message);
    } finally {
      setBusyId(null);
    }
  }

  async function markAsApplied(posting: Internship) {
    const previousPostings = postings;
    setBusyId(posting.id);
    setError("");
    setPostings((current) =>
      current.map((item) =>
        item.id === posting.id ? { ...item, tracker_status: "Applied" } : item,
      ),
    );
    try {
      const card = await createTrackerCardFromInternship(posting.id, "Applied");
      setPostings((current) =>
        current.map((item) =>
          item.id === posting.id ? { ...item, tracker_status: card.status } : item,
        ),
      );
    } catch (err) {
      setPostings(previousPostings);
      setError((err as Error).message);
    } finally {
      setBusyId(null);
    }
  }

  const base = postings.filter(p => includeHidden || !p.hidden);
  const tests: [string, (p: Internship) => boolean][] = [
    ["Search", p => !query || `${p.title} ${p.company} ${p.description}`.toLowerCase().includes(query.toLowerCase())],
    ["Role", p => !role || p.title === role],
    ["Location", p => !location || p.location === location],
    ["Stipend", p => !stipend || (p.stipend_inr_month !== null && p.stipend_inr_month >= Number(stipend))],
    ["Remote", p => !remote || p.remote],
    ["Saved", p => !savedOnly || p.saved],
    ["Preferences", p => !preferredOnly || p.matches_preferences !== false],
  ];
  const filtered = base.filter(p => tests.every(([, predicate]) => predicate(p)));
  const removed = tests.map(([label, predicate]) => ({ label, count: base.filter(p => !predicate(p)).length })).sort((a, b) => b.count - a.count)[0];
  const visible = [...filtered].sort((a, b) => sort === "newest"
    ? (Date.parse(b.published_at || "") || 0) - (Date.parse(a.published_at || "") || 0)
    : sort === "stipend" ? (b.stipend_inr_month ?? -1) - (a.stipend_inr_month ?? -1) : b.match_score - a.match_score);
  const hiddenCount = postings.filter(p => p.hidden).length;
  const outsidePreferences = base.filter(p => p.matches_preferences === false).length;
  function resetFilters() {
    setQuery(""); setRole(""); setLocation(""); setStipend(""); setRemote(false); setSavedOnly(false); setPreferredOnly(false);
  }
  return (
    <main id="main-content" tabIndex={-1} className="browse-page">
      <div className="page-heading"><h1>{home ? "Find your next opportunity." : "Internships"}</h1>
        <p>{home ? "A place to start. A next step to make yours." : "Explore opportunities and save the ones you like."}</p></div>
      <form className="search-row" onSubmit={event => { event.preventDefault(); if (home) window.location.assign("/internships?q=" + encodeURIComponent(query)); }}>
        <label className="sr-only" htmlFor="job-search">Search internships</label>
        <Input id="job-search" type="search" placeholder="Search by role, company or keyword" value={query} onChange={event => setQuery(event.target.value)} />
        <Button type="submit" className="primary-button">Search</Button>
      </form>
      {!home && <div className="filter-row">
        <label>Role<select value={role} onChange={event => setRole(event.target.value)}><option value="">All roles</option>{[...new Set(postings.map(p => p.title))].sort().map(title => <option key={title}>{title}</option>)}</select></label>
        <label>Location<select value={location} onChange={event => setLocation(event.target.value)}><option value="">All locations</option>{[...new Set(postings.map(p => p.location))].sort().map(city => <option key={city}>{city}</option>)}</select></label>
        <label>Stipend<select value={stipend} onChange={event => setStipend(event.target.value)}><option value="">Any amount</option>{[5000, 10000, 15000, 25000].map(n => <option value={n} key={n}>₹{n.toLocaleString("en-IN")}+ / month</option>)}</select></label>
        <label>Work mode<select value={remote ? "remote" : ""} onChange={event => setRemote(event.target.value === "remote")}><option value="">Any</option><option value="remote">Remote</option></select></label>
        <label>Saved<select aria-label="Saved only" value={savedOnly ? "saved" : ""} onChange={event => setSavedOnly(event.target.value === "saved")}><option value="">All internships</option><option value="saved">Saved only</option></select></label>
        <label>Sort<select value={sort} onChange={event => setSort(event.target.value)}><option value="match">Best match</option><option value="newest">Newest</option><option value="stipend">Highest stipend</option></select></label>
      </div>}
      {home && !resourcesLoading && !resourcesError && !hasResumes && <p className="resume-prompt"><Link href="/resumes">Upload a resume</Link> to find opportunities that fit your experience.</p>}
      {error && <ErrorState message={error} onRetry={loadPostings} />}
      {home && resourcesError && <p role="alert">Your application summary is unavailable. <Link href="/tracker">Open tracker</Link></p>}
      {loading && <LoadingState label="Finding internships…" />}
      {!loading && !error && <>
        <div className="results-heading"><h2>{home ? "Top matches for you" : `${visible.length} ${visible.length === 1 ? "internship" : "internships"}`}</h2>
          {!home && <Button onClick={resetFilters}>Clear filters</Button>}</div>
        {!home && outsidePreferences > 0 && <p className="result-note">{outsidePreferences} opportunities outside your saved preferences. {preferredOnly
          ? <Button onClick={() => setPreferredOnly(false)}>Show them</Button>
          : <Button onClick={() => setPreferredOnly(true)}>Only show preferred matches</Button>}</p>}
        {!home && stipend && <p className="result-note">Only postings with a stated stipend can meet this minimum.</p>}
        {!home && hiddenCount > 0 && <p className="result-note">{hiddenCount} internships you hid. <Button onClick={() => setIncludeHidden(!includeHidden)}>{includeHidden ? "Exclude hidden" : "Show hidden"}</Button></p>}
        {visible.length === 0 && <EmptyState>{base.length === 0
          ? hiddenCount > 0 ? "All available internships are hidden. Use Show hidden to see them." : "No internships are available yet. Try again later."
          : `No internships match these filters yet. ${removed.label} excludes ${removed.count} of ${base.length} opportunities.`}
          {base.length > 0 && <Button onClick={resetFilters}>Relax filters</Button>}
        </EmptyState>}
      </>}
      <div className="job-grid">
        {(home ? visible.slice(0, 6) : visible).map(posting => <InternshipCard key={posting.id} posting={posting} open={() => { detailTrigger.current = document.activeElement as HTMLElement; setSelected(posting.id); }} action={values => void updateAction(posting, values)} busy={busyId === posting.id} />)}
      </div>
      {home && !resourcesLoading && !resourcesError && <section className="applications-summary"><h2>Your applications</h2><p>{trackerCards.length} tracked · {trackerCards.filter(c => c.status !== "Saved" && c.status !== "Withdrawn").length} applied</p><Link href="/tracker">View tracker →</Link></section>}
      {selected && <div className="detail-backdrop" onClick={() => setSelected(null)}>
        {postings.filter(posting => posting.id === selected).map(posting => <JobDetail key={posting.id} posting={posting}
          busy={busyId === posting.id} onClose={() => setSelected(null)}
          onSave={() => void updateAction(posting, { saved: !posting.saved })}
          onApplied={() => void markAsApplied(posting)} />)}
      </div>}
    </main>
  );
}
