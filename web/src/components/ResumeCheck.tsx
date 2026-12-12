"use client";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, checkResume, FitCheck, FitNote, flagRequirement, writeShortNote } from "@/lib/api";
import { Button, ErrorState, LoadingState } from "./ui";

const VISIBLE_ROWS = 6;
const TIER_TITLES: Record<string, string> = {
  required: "Required",
  preferred: "Nice to have",
  eligibility: "Eligibility",
};

function friendly(error: unknown): string {
  if (error instanceof ApiError && error.status === 429) {
    return `You are going a little fast. Try again in ${error.retryAfter ?? 30} seconds.`;
  }
  return error instanceof Error ? error.message : "Something went wrong.";
}

export function formatScore(score: number): string {
  return Number.isInteger(score) ? String(score) : score.toFixed(1);
}

async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    return false;
  }
}

export default function ResumeCheck({ internshipId }: { internshipId: string }) {
  const [check, setCheck] = useState<FitCheck | null>(null);
  const [resumeId, setResumeId] = useState<string | undefined>(undefined);
  const [changing, setChanging] = useState(false);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [needsResume, setNeedsResume] = useState(false);
  const [note, setNote] = useState<FitNote | null>(null);
  const [noteText, setNoteText] = useState("");
  const [noteBusy, setNoteBusy] = useState(false);
  const [noteError, setNoteError] = useState("");
  const [copied, setCopied] = useState<"" | "yes" | "no">("");
  const [showAll, setShowAll] = useState(false);
  const latest = useRef(0);
  const started = useRef<string | null>(null);

  const load = useCallback((chosen: string | undefined) => {
    const id = ++latest.current;
    setLoading(true);
    setError("");
    setNeedsResume(false);
    checkResume(internshipId, chosen)
      .then(result => { if (id === latest.current) setCheck(result); })
      .catch((err: unknown) => {
        if (id !== latest.current) return;
        if (err instanceof ApiError && err.status === 409) setNeedsResume(true);
        else setError(friendly(err));
      })
      .finally(() => { if (id === latest.current) setLoading(false); });
  }, [internshipId]);

  useEffect(() => {
    // Development StrictMode re-runs effects on the same instance; do not fetch twice.
    if (started.current === internshipId) return;
    started.current = internshipId;
    load(undefined);
  }, [internshipId, load]);

  function chooseResume(value: string) {
    const next = value || undefined;
    setResumeId(next);
    setNote(null);
    setNoteText("");
    load(next);
  }

  async function setWrong(key: string, wrong: boolean) {
    setBusy(true);
    setError("");
    try {
      setCheck(await flagRequirement(internshipId, key, wrong, resumeId));
      setNote(null);
      setNoteText("");
    } catch (err) {
      setError(friendly(err));
    } finally {
      setBusy(false);
    }
  }

  async function makeNote() {
    setNoteBusy(true);
    setNoteError("");
    setCopied("");
    try {
      const result = await writeShortNote(internshipId, resumeId);
      setNote(result);
      setNoteText(result.note);
    } catch (err) {
      setNoteError(friendly(err));
    } finally {
      setNoteBusy(false);
    }
  }

  async function copy() {
    setCopied((await copyText(noteText)) ? "yes" : "no");
  }

  if (loading && !check) return <LoadingState label="Checking your resume…" />;
  if (needsResume) {
    return <section className="fit-panel" aria-label="Check my resume">
      <p>Upload a resume to see how well it fits this internship.</p>
      <Link href="/resumes" className="text-link">Upload a resume</Link>
    </section>;
  }
  if (error && !check) return <ErrorState message={error} onRetry={() => load(resumeId)} />;
  if (!check) return null;

  const ordered = (["required", "preferred", "eligibility"] as const)
    .flatMap(tier => check.requirements.filter(row => row.tier === tier));
  const shown = showAll ? ordered : ordered.slice(0, VISIBLE_ROWS);
  const groups = (["required", "preferred", "eligibility"] as const)
    .map(tier => ({ tier, rows: shown.filter(row => row.tier === tier) }))
    .filter(group => group.rows.length > 0);

  return <section className="fit-panel" aria-label="Check my resume" aria-busy={loading || busy}>
    <h3>Check my resume</h3>
    <p className="fit-using">Using: <strong>{check.resume.label}</strong>
      {check.resumes.length > 1 && <> (<button type="button" className="text-button" aria-expanded={changing} onClick={() => setChanging(!changing)}>change</button>)</>}
    </p>
    {changing && <label className="fit-change">Resume to use
      <select value={resumeId ?? ""} onChange={event => { chooseResume(event.target.value); setChanging(false); }}>
        <option value="">Best match for this internship</option>
        {check.resumes.map(option => <option key={option.id} value={option.id}>{option.label}</option>)}
      </select>
    </label>}
    {error && <p role="alert" className="fit-error">{error}</p>}

    <div className="fit-score">
      {check.score === null
        ? <p className="fit-score-none">Not enough detail to score</p>
        : <p className="fit-score-value" aria-label={`Fit ${formatScore(check.score)} out of 5`}><strong>{formatScore(check.score)}</strong><span> / 5</span></p>}
      <p className="fit-summary">{check.summary}</p>
    </div>
    {check.breakdown.length > 0 && <dl className="fit-breakdown">
      {check.breakdown.map(row => <div key={row.label}><dt>{row.label}</dt><dd>{row.detail}</dd></div>)}
    </dl>}

    {groups.map(group => <div key={group.tier} className="fit-group">
      <h4>{TIER_TITLES[group.tier]}</h4>
      <ul className="fit-rows">
        {group.rows.map(row => <li key={row.key}>
          <span className={`fit-status ${row.status}`}>{row.status === "covered" ? "Covered" : "Missing"}</span>
          <span className="fit-label">{row.label}{row.support && <span className="fit-support">“{row.support}”</span>}</span>
          <button type="button" className="text-button fit-flag" disabled={busy} aria-label={`Not a real requirement: ${row.label}`} title="Remove this from your score" onClick={() => void setWrong(row.key, true)}>Not right?</button>
        </li>)}
      </ul>
    </div>)}
    {ordered.length > VISIBLE_ROWS && <button type="button" className="text-button fit-more" aria-expanded={showAll} onClick={() => setShowAll(!showAll)}>{showAll ? "Show fewer" : `Show all ${ordered.length} requirements`}</button>}
    {check.flagged.length > 0 && <p className="fit-removed">Removed from your score: {check.flagged.map((item, index) => <span key={item.key}>{index > 0 && ", "}{item.label} <button type="button" className="text-button" disabled={busy} aria-label={`Restore ${item.label}`} onClick={() => void setWrong(item.key, false)}>Restore</button></span>)}</p>}

    {check.suggestions.length > 0 && <div className="fit-group">
      <h4>How to improve</h4>
      <ul className="fit-suggestions">{check.suggestions.map(text => <li key={text}>{text}</li>)}</ul>
    </div>}
    <p className="fit-disclaimer">{check.disclaimer}</p>

    <div className="fit-note">
      <h3>Short note</h3>
      {!note && <Button type="button" disabled={noteBusy} onClick={() => void makeNote()}>{noteBusy ? "Writing…" : "Write a short note"}</Button>}
      {noteError && <p role="alert" className="fit-error">{noteError}</p>}
      {note && <>
        {note.message && <p className="fit-note-message" role="status">{note.message}</p>}
        {note.note !== "" || noteText !== "" ? <>
          <label className="sr-only" htmlFor="short-note">Short note</label>
          <textarea id="short-note" rows={11} value={noteText} onChange={event => { setNoteText(event.target.value); setCopied(""); }} />
          <div className="fit-note-actions">
            <Button type="button" onClick={() => void copy()}>Copy</Button>
            <Button type="button" disabled={noteBusy} onClick={() => void makeNote()}>{noteBusy ? "Writing…" : "Write again"}</Button>
            {copied === "yes" && <span role="status">Copied</span>}
            {copied === "no" && <span role="status">Copy did not work. Select the text and copy it.</span>}
          </div>
        </> : null}
      </>}
    </div>
  </section>;
}
