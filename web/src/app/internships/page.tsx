"use client";
import { Button, Input, LoadingState, EmptyState, ErrorState } from "@/components/ui";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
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

export default function InternshipsPage() {
  const [loading, setLoading] = useState(true);
  const [postings, setPostings] = useState<Internship[]>([]);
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
  const [retrievalStrategy, setRetrievalStrategy] = useState<RetrievalStrategy>("hybrid");
  const [selectedResumeByPosting, setSelectedResumeByPosting] = useState<
    Record<string, string>
  >({});
  const [draftByPosting, setDraftByPosting] = useState<Record<string, ReviewedDraft>>({});
  const [draftBusyId, setDraftBusyId] = useState<string | null>(null);
  const [draftSavedId, setDraftSavedId] = useState<string | null>(null);
  const [draftResourcesLoading, setDraftResourcesLoading] = useState(true);

  const loadPostings = useCallback(() => {
    setError("");
    setLoading(true);
    listInternships({ savedOnly, includeHidden })
      .then(setPostings)
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }, [includeHidden, savedOnly]);

  useEffect(() => {
    loadPostings();
  }, [loadPostings]);

  useEffect(() => {
    Promise.all([listResumes(), listTrackerCards()])
      .then(([resumeItems, cards]) => {
        setResumes(resumeItems.filter((resume) => resume.status === "reviewed"));
        setTrackerCards(cards);
      })
      .catch((err: Error) => setError(err.message))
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

  return (
    <main id="main-content" tabIndex={-1} className="mx-auto min-h-[55vh] max-w-5xl px-6 py-10">
      <div className="mb-6 flex items-center justify-between">
        <div>
          <p className="text-sm font-semibold text-indigo-600">Grounded fit evidence and drafts</p>
          <h1 className="text-2xl font-bold text-slate-900">Internships</h1>
        </div>
        <Link href="/app" className="text-sm font-medium text-slate-700 hover:text-indigo-600">
          Dashboard
        </Link>
        <Link href="/tracker" className="text-sm font-medium text-slate-700 hover:text-indigo-600">
          Application tracker
        </Link>
      </div>
      {error && <ErrorState message={error} onRetry={loadPostings} />}
      <div className="mb-5 flex flex-wrap gap-5 text-sm text-slate-700">
        <label className="flex items-center gap-2">
          <Input
            type="checkbox"
            checked={savedOnly}
            onChange={(event) => setSavedOnly(event.target.checked)}
          />
          Saved only
        </label>
        <label className="flex items-center gap-2">
          <Input
            type="checkbox"
            checked={includeHidden}
            onChange={(event) => setIncludeHidden(event.target.checked)}
          />
          Include hidden
        </label>
        <label className="flex items-center gap-2">
          Retrieval
          <select
            aria-label="Evidence retrieval strategy"
            value={retrievalStrategy}
            onChange={(event) => {
              setRetrievalStrategy(event.target.value as RetrievalStrategy);
              setEvidenceByPosting({});
            }}
            className="rounded border border-slate-300 px-2 py-1"
          >
            <option value="hybrid">Hybrid</option>
            <option value="keyword">Keyword</option>
            <option value="dense">Dense</option>
          </select>
        </label>
      </div>
      {loading && <LoadingState label="Finding internships…" />}
      {!loading && postings.length === 0 && !error && (
        <EmptyState>
          No internships match these filters yet.
        </EmptyState>
      )}
      <div className="grid gap-4">
        {postings.map((posting) => (
          <article key={posting.id} className="rounded-xl border border-slate-200 bg-white p-5">
            <div className="flex items-start justify-between gap-4">
              <div>
                <h2 className="font-semibold text-slate-900">{posting.title}</h2>
                <p className="mt-1 text-sm text-slate-600">
                  {posting.company} · {posting.location}
                </p>
                <p className="mt-1 text-sm font-medium text-indigo-700">
                  Match score: {posting.match_score.toFixed(0)}%
                </p>
              </div>
              <span className="rounded-full bg-slate-100 px-2.5 py-1 text-xs text-slate-600">
                {posting.source}
              </span>
            </div>
            {posting.skills.length > 0 && (
              <p className="mt-3 text-xs text-slate-500">Skills: {posting.skills.join(", ")}</p>
            )}
            <ul className="mt-3 list-disc space-y-1 pl-5 text-sm text-slate-700">
              {posting.match_reasons.map((reason) => <li key={reason}>{reason}</li>)}
            </ul>
            <p className="mt-3 text-sm text-slate-700">
              {posting.stipend_disclosed
                ? `₹${posting.stipend_inr_month?.toLocaleString("en-IN")}/month`
                : "Stipend not disclosed"}
            </p>
            {posting.url && (
              <a
                href={posting.url}
                target="_blank"
                rel="noreferrer"
                className="mt-4 inline-block text-sm font-medium text-indigo-600"
              >
                View posting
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
                  : "Mark applied"}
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
                {evidenceLoadingId === posting.id ? "Finding evidence..." : "Show resume evidence"}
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
                  <option value="">Choose reviewed resume</option>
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
                Review a resume before creating a grounded draft.
              </p>
            )}
            {draftByPosting[posting.id] && (
              <section
                aria-label={`Review draft for ${posting.title}`}
                className="mt-4 space-y-3 rounded-lg border border-indigo-200 bg-indigo-50 p-4"
              >
                <div>
                  <h3 className="font-semibold text-slate-900">Review and edit your draft</h3>
                  <p className="mt-1 text-xs text-slate-600">
                    {draftByPosting[posting.id].draft.used_fallback
                      ? "Created with the extractive fallback; no model-generated draft was used."
                      : "Model-assisted draft. Every claim must remain an exact cited resume excerpt."}
                  </p>
                  {draftByPosting[posting.id].draft.fallback_reason && (
                    <p className="mt-1 text-xs text-slate-600">
                      {draftByPosting[posting.id].draft.fallback_reason}
                    </p>
                  )}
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
                      <span className="mt-1 block text-slate-500">
                        Citation: {claim.source_chunk_ids.join(", ")}
                      </span>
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
                      <span className="mt-1 block text-slate-500">
                        Citation: {claim.source_chunk_ids.join(", ")}
                      </span>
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
                    {draftBusyId === posting.id ? "Saving..." : "I reviewed this — attach to tracker"}
                  </Button>
                  {draftSavedId === posting.id && (
                    <p role="status" className="text-sm text-green-700">
                      Reviewed draft attached to your tracker card.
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
                  Extractive evidence · {evidenceByPosting[posting.id].strategy}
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
                      {item.posting_source_chunk_id && (
                        <p className="text-xs text-slate-500">
                          Posting citation: {item.posting_source_chunk_id}
                        </p>
                      )}
                      {item.evidence.length === 0 ? (
                        <p className="mt-1 text-slate-500">No supporting resume evidence found.</p>
                      ) : (
                        <ul className="mt-1 list-disc space-y-2 pl-5">
                          {item.evidence.map((hit) => (
                            <li key={hit.source_chunk_id}>
                              <p>{hit.text}</p>
                              <p className="text-xs text-slate-500">
                                {hit.source} · {hit.section_label} · Score {hit.score.toFixed(3)} ·
                                Citation {hit.source_chunk_id}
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
          </article>
        ))}
      </div>
    </main>
  );
}
