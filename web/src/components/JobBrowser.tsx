"use client";
import { Button, Input, LoadingState, EmptyState, ErrorState } from "@/components/ui";

import Link from "next/link";
import { InternshipCard } from "@/components/InternshipCard";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  AgentDraft,
  attachAgentDraft,
  createTrackerCardFromInternship,
  DraftClaim,
  EvidenceResponse,
  generateAgentDraft,
  getInternshipEvidence,
  Internship,
  listResumes,
  listInternships,
  listTrackerCards,
  RetrievalStrategy,
  Resume,
  TrackerCard,
  updateInternshipAction,
} from "@/lib/api";

interface ReviewedDraft {
  draft: AgentDraft;
  fitClaims: DraftClaim[];
  resumeEmphasis: DraftClaim[];
}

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
  const [resumes, setResumes] = useState<Resume[]>([]);
  const [trackerCards, setTrackerCards] = useState<TrackerCard[]>([]);
  const [error, setError] = useState("");
  const [savedOnly, setSavedOnly] = useState(false);
  const [includeHidden, setIncludeHidden] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [evidenceByPosting, setEvidenceByPosting] = useState<Record<string, EvidenceResponse>>(
    {},
  );
  const [evidenceLoadingId, setEvidenceLoadingId] = useState<string | null>(null);
  const retrievalStrategy: RetrievalStrategy = "hybrid";
  const [selectedResumeByPosting, setSelectedResumeByPosting] = useState<
    Record<string, string>
  >({});
  const [draftByPosting, setDraftByPosting] = useState<Record<string, ReviewedDraft>>({});
  const [draftBusyId, setDraftBusyId] = useState<string | null>(null);
  const [draftSavedId, setDraftSavedId] = useState<string | null>(null);
  const [draftResourcesLoading, setDraftResourcesLoading] = useState(true);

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
        setResumes(resumeItems.filter((resume) => resume.status === "reviewed"));
        setTrackerCards(cards);
      })
      .catch((err: Error) => setResourcesError(err.message))
      .finally(() => setDraftResourcesLoading(false));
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

  async function loadEvidence(posting: Internship) {
    setEvidenceLoadingId(posting.id);
    setError("");
    try {
      const evidence = await getInternshipEvidence(posting.id, retrievalStrategy);
      setEvidenceByPosting((current) => ({ ...current, [posting.id]: evidence }));
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setEvidenceLoadingId(null);
    }
  }

  async function createDraft(posting: Internship) {
    const resumeId = selectedResumeByPosting[posting.id];
    if (!resumeId) {
      setError("Choose a reviewed resume before generating a draft.");
      return;
    }
    setDraftBusyId(posting.id);
    setDraftSavedId(null);
    setError("");
    try {
      const draft = await generateAgentDraft({
        internship_id: posting.id,
        resume_id: resumeId,
        strategy: retrievalStrategy,
      });
      setDraftByPosting((current) => ({
        ...current,
        [posting.id]: {
          draft,
          fitClaims: draft.fit_claims.map((claim) => ({ ...claim })),
          resumeEmphasis: draft.resume_emphasis.map((claim) => ({ ...claim })),
        },
      }));
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setDraftBusyId(null);
    }
  }

  function editDraftClaim(
    postingId: string,
    group: "fitClaims" | "resumeEmphasis",
    claimIndex: number,
    text: string,
  ) {
    setDraftByPosting((current) => {
      const reviewed = current[postingId];
      if (!reviewed) return current;
      const claims = [...reviewed[group]];
      claims[claimIndex] = { ...claims[claimIndex], text };
      return { ...current, [postingId]: { ...reviewed, [group]: claims } };
    });
  }

  async function attachReviewedDraft(posting: Internship) {
    const reviewed = draftByPosting[posting.id];
    if (!reviewed) return;
    setDraftBusyId(posting.id);
    setDraftSavedId(null);
    setError("");
    try {
      let card = trackerCards.find((item) => item.internship_id === posting.id);
      if (!card) {
        const createdCard = await createTrackerCardFromInternship(posting.id, "Saved");
        card = createdCard;
        setTrackerCards((current) => [...current, createdCard]);
      }
      const updatedCard = await attachAgentDraft(reviewed.draft.draft_id, {
        tracker_card_id: card.id,
        reviewed: true,
        fit_claims: reviewed.fitClaims,
        resume_emphasis: reviewed.resumeEmphasis,
      });
      setTrackerCards((current) =>
        current.map((item) => (item.id === updatedCard.id ? updatedCard : item)),
      );
      setDraftSavedId(posting.id);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setDraftBusyId(null);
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
      {home && !draftResourcesLoading && !resourcesError && !hasResumes && <p className="resume-prompt"><Link href="/resumes">Upload a resume</Link> to find opportunities that fit your experience.</p>}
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
      {home && !draftResourcesLoading && !resourcesError && <section className="applications-summary"><h2>Your applications</h2><p>{trackerCards.length} tracked · {trackerCards.filter(c => c.status !== "Saved" && c.status !== "Withdrawn").length} applied</p><Link href="/tracker">View tracker →</Link></section>}
      {selected && <div className="detail-backdrop" onClick={() => setSelected(null)}>
        <section role="dialog" aria-modal="true" aria-label="Job details" className="job-detail" onClick={event => event.stopPropagation()} onKeyDown={event => { if (event.key === "Escape") setSelected(null);
            if (event.key === "Tab") {
              const controls = Array.from(event.currentTarget.querySelectorAll<HTMLElement>('button:not(:disabled), a[href], input, select, textarea'));
              const first = controls[0], last = controls[controls.length - 1];
              if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last?.focus(); }
              else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first?.focus(); }
            } }}>
          <Button autoFocus onClick={() => setSelected(null)}>Close details</Button>
          {postings.filter(posting => posting.id === selected).map(posting => <div key={posting.id}>
            <h2>{posting.title}</h2><p>{posting.company} · {posting.location}</p>
            <p className="detail-description">{posting.description.replace(/<[^>]*>/g, " ")}</p>
            {posting.url && (
              <a
                href={posting.url}
                target="_blank"
                rel="noreferrer"
                className="mt-4 inline-block text-sm font-medium text-indigo-600"
              >
                Apply on company site
              </a>
            )}
            <div className="mt-4 flex flex-wrap gap-2">
              <Button
                type="button"
                disabled={
                  busyId === posting.id ||
                  (posting.tracker_status !== null && posting.tracker_status !== "Saved")
                }
                onClick={() => markAsApplied(posting)}
                className="rounded-md border border-indigo-300 px-3 py-1.5 text-sm disabled:opacity-50"
              >
                {posting.tracker_status && posting.tracker_status !== "Saved"
                  ? `In tracker: ${posting.tracker_status}`
                  : "I applied externally"}
              </Button>
              <Button
                type="button"
                disabled={busyId === posting.id}
                aria-pressed={posting.saved}
                onClick={() => updateAction(posting, { saved: !posting.saved })}
                className="rounded-md border border-slate-300 px-3 py-1.5 text-sm disabled:opacity-50"
              >
                {posting.saved ? "Unsave" : "Save"}
              </Button>
              <Button
                type="button"
                disabled={busyId === posting.id}
                aria-pressed={posting.hidden}
                onClick={() => updateAction(posting, { hidden: !posting.hidden })}
                className="rounded-md border border-slate-300 px-3 py-1.5 text-sm disabled:opacity-50"
              >
                {posting.hidden ? "Unhide" : "Hide"}
              </Button>
              <Button
                type="button"
                disabled={busyId === posting.id}
                aria-pressed={posting.feedback === "relevant"}
                onClick={() =>
                  updateAction(posting, {
                    feedback: posting.feedback === "relevant" ? null : "relevant",
                  })
                }
                className="rounded-md border border-slate-300 px-3 py-1.5 text-sm disabled:opacity-50"
              >
                Relevant
              </Button>
              <Button
                type="button"
                disabled={busyId === posting.id}
                aria-pressed={posting.feedback === "not_relevant"}
                onClick={() =>
                  updateAction(posting, {
                    feedback: posting.feedback === "not_relevant" ? null : "not_relevant",
                  })
                }
                className="rounded-md border border-slate-300 px-3 py-1.5 text-sm disabled:opacity-50"
              >
                Not relevant
              </Button>
              <Button
                type="button"
                disabled={evidenceLoadingId === posting.id}
                onClick={() => loadEvidence(posting)}
                className="rounded-md border border-indigo-300 px-3 py-1.5 text-sm disabled:opacity-50"
              >
                {evidenceLoadingId === posting.id ? "Finding evidence..." : "Check my resume"}
              </Button>
              <label className="flex items-center gap-2 text-sm text-slate-700">
                Resume for draft
                <select
                  aria-label={`Resume for ${posting.title} draft`}
                  value={selectedResumeByPosting[posting.id] ?? ""}
                  disabled={draftResourcesLoading}
                  onChange={(event) =>
                    {
                      setSelectedResumeByPosting((current) => ({
                        ...current,
                        [posting.id]: event.target.value,
                      }));
                      setDraftByPosting((current) => {
                        const next = { ...current };
                        delete next[posting.id];
                        return next;
                      });
                      setDraftSavedId(null);
                    }
                  }
                  className="rounded border border-slate-300 bg-white px-2 py-1.5"
                >
                  <option value="">Choose a resume</option>
                  {resumes.map((resume) => (
                    <option key={resume.id} value={resume.id}>
                      {resume.label}
                    </option>
                  ))}
                </select>
              </label>
              <Button
                type="button"
                disabled={
                  draftBusyId === posting.id ||
                  draftResourcesLoading ||
                  !selectedResumeByPosting[posting.id] ||
                  resumes.length === 0
                }
                onClick={() => void createDraft(posting)}
                className="rounded-md border border-indigo-300 px-3 py-1.5 text-sm disabled:opacity-50"
              >
                {draftBusyId === posting.id ? "Drafting..." : "Draft fit note"}
              </Button>
            </div>
            {resumes.length === 0 && (
              <p className="mt-2 text-sm text-slate-600">
                Upload and save a resume to write a note.
              </p>
            )}
            {draftByPosting[posting.id] && (
              <section
                aria-label={`Draft for ${posting.title}`}
                className="mt-4 space-y-3 rounded-lg border border-indigo-200 bg-indigo-50 p-4"
              >
                <div>
                  <h3 className="font-semibold text-slate-900">Edit your note</h3>
                  <p className="mt-1 text-xs text-slate-600">
                    {draftByPosting[posting.id].draft.used_fallback
                      ? "Created from your resume. AI writing is unavailable."
                      : "Created from your resume. You can edit the text before saving."}
                  </p>

                </div>
                <div className="space-y-2">
                  <h4 className="text-sm font-semibold text-slate-800">Why I fit</h4>
                  {draftByPosting[posting.id].fitClaims.map((claim, index) => (
                    <label
                      key={`${claim.source_chunk_ids.join("-")}-${index}`}
                      className="block text-xs font-medium text-slate-700"
                    >
                      {claim.requirement ?? "Resume evidence"}
                      <textarea
                        aria-label={`Fit claim ${index + 1} for ${posting.title}`}
                        maxLength={350}
                        value={claim.text}
                        onChange={(event) =>
                          editDraftClaim(posting.id, "fitClaims", index, event.target.value)
                        }
                        rows={2}
                        className="mt-1 block w-full rounded border border-slate-300 bg-white p-2 text-sm"
                      />
                    </label>
                  ))}
                </div>
                <div className="space-y-2">
                  <h4 className="text-sm font-semibold text-slate-800">Emphasize these resume bullets</h4>
                  {draftByPosting[posting.id].resumeEmphasis.map((claim, index) => (
                    <label
                      key={`${claim.source_chunk_ids.join("-")}-${index}`}
                      className="block text-xs font-medium text-slate-700"
                    >
                      {claim.requirement ?? "Resume evidence"}
                      <textarea
                        aria-label={`Resume emphasis ${index + 1} for ${posting.title}`}
                        maxLength={350}
                        value={claim.text}
                        onChange={(event) =>
                          editDraftClaim(posting.id, "resumeEmphasis", index, event.target.value)
                        }
                        rows={2}
                        className="mt-1 block w-full rounded border border-slate-300 bg-white p-2 text-sm"
                      />
                    </label>
                  ))}
                </div>
                <div className="flex flex-wrap items-center gap-3">
                  <Button
                    type="button"
                    disabled={
                      draftBusyId === posting.id ||
                      draftByPosting[posting.id].fitClaims.length === 0
                    }
                    onClick={() => void attachReviewedDraft(posting)}
                    className="rounded-md bg-indigo-600 px-3 py-1.5 text-sm font-medium text-white disabled:opacity-50"
                  >
                    {draftBusyId === posting.id ? "Saving..." : "Save note to tracker"}
                  </Button>
                  {draftSavedId === posting.id && (
                    <p role="status" className="text-sm text-green-700">
                      Note saved to your tracker card.
                    </p>
                  )}
                </div>
              </section>
            )}
            {evidenceByPosting[posting.id] && (
              <section
                aria-label={`Resume evidence for ${posting.title}`}
                className="mt-4 rounded-lg bg-indigo-50 p-4"
              >
                <h3 className="font-medium text-slate-900">
                  Your resume and this role
                </h3>
                {evidenceByPosting[posting.id].requirements.length === 0 && (
                  <p className="mt-2 text-sm text-slate-600">
                    No extracted requirements or skills are available for this posting.
                  </p>
                )}
                <ul className="mt-2 space-y-3">
                  {evidenceByPosting[posting.id].requirements.map((item, index) => (
                    <li key={`${item.requirement}-${index}`} className="text-sm text-slate-700">
                      <p className="font-medium">Requirement: {item.requirement}</p>
                      {item.evidence.length === 0 ? (
                        <p className="mt-1 text-slate-500">No supporting resume evidence found.</p>
                      ) : (
                        <ul className="mt-1 list-disc space-y-2 pl-5">
                          {item.evidence.map((hit) => (
                            <li key={hit.source_chunk_id}>
                              <p>{hit.text}</p>
                              <p className="text-xs text-slate-500">
                                {hit.source} · {hit.section_label}
                              </p>
                            </li>
                          ))}
                        </ul>
                      )}
                    </li>
                  ))}
                </ul>
              </section>
            )}
            <p className="mt-2 text-xs text-slate-500">
              Marking applied only updates your tracker; it does not submit an application.
            </p>
          </div>)}
        </section></div>}
    </main>
  );
}
