"use client";
import { useState } from "react";
import type { Internship } from "@/lib/api";
import ResumeCheck from "./ResumeCheck";
import { Button } from "./ui";

function plain(description: string): string {
  return description.replace(/<[^>]*>/g, " ").replace(/[ \t]+/g, " ").trim();
}

function stipendText(posting: Internship): string {
  return posting.stipend_disclosed && posting.stipend_inr_month !== null
    ? `₹${posting.stipend_inr_month.toLocaleString("en-IN")}/month` : "Stipend not stated";
}

export function JobDetail({ posting, busy, onClose, onSave, onApplied }: {
  posting: Internship; busy: boolean; onClose: () => void;
  onSave: () => void; onApplied: () => void;
}) {
  const [checking, setChecking] = useState(false);
  const [expanded, setExpanded] = useState(false);
  const text = plain(posting.description);
  const long = text.length > 700;
  const applied = posting.tracker_status !== null && posting.tracker_status !== "Saved";
  const facts = [
    posting.remote ? "Remote" : null,
    stipendText(posting),
    posting.duration && !/^[-\s]*0(?:\D|$)/.test(posting.duration) ? posting.duration : null,
    posting.deadline ? `Apply by ${posting.deadline}` : null,
  ].filter(Boolean).join(" · ");
  return <section role="dialog" aria-modal="true" aria-label="Job details" className="job-detail"
    onClick={event => event.stopPropagation()}
    onKeyDown={event => {
      if (event.key === "Escape") { onClose(); return; }
      if (event.key !== "Tab") return;
      const controls = Array.from(event.currentTarget.querySelectorAll<HTMLElement>(
        'button:not(:disabled), a[href], input, select, textarea'));
      const first = controls[0], last = controls[controls.length - 1];
      if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last?.focus(); }
      else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first?.focus(); }
    }}>
    <Button autoFocus onClick={onClose}>Close details</Button>
    <h2>{posting.title}</h2>
    <p className="detail-company">{posting.company} · {posting.location || "Location not stated"}</p>
    <p className="detail-facts">{facts}</p>
    <div className="detail-actions">
      {posting.url && <a href={posting.url} target="_blank" rel="noopener noreferrer" className="apply-link">Apply on company site</a>}
      <Button type="button" disabled={busy} aria-pressed={posting.saved} onClick={onSave}>{posting.saved ? "Saved" : "Save"}</Button>
      <Button type="button" disabled={busy || applied} onClick={onApplied}>{applied ? `In tracker: ${posting.tracker_status}` : "I applied"}</Button>
    </div>
    <p className="detail-help">After you apply on the company site, choose “I applied” to track it. Nothing is sent from here.</p>
    <p className={expanded || !long ? "detail-description" : "detail-description clamped"}>{text}</p>
    {long && <button type="button" className="text-button" aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>{expanded ? "Show less" : "Show full description"}</button>}
    {!checking
      ? <div className="detail-check"><Button type="button" onClick={() => setChecking(true)}>Check my resume</Button></div>
      : <ResumeCheck key={posting.id} internshipId={posting.id} />}
  </section>;
}
