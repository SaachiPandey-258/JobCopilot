"use client";
import type { Internship } from "@/lib/api";
import { Button } from "./ui";

export function InternshipCard({ posting, open, action, busy = false }: {
  posting: Internship; open: () => void;
  action: (values: { saved?: boolean; hidden?: boolean }) => void; busy?: boolean;
}) {
  return <article className="job-card">
    <button type="button" className="job-open" onClick={open} aria-label={`Open ${posting.title} at ${posting.company}`}>
      <span className="job-title">{posting.title}</span>
      <span className="job-company">{posting.company}</span>
      <span className="job-meta">{posting.location || "Location not stated"}</span>
      <span className="job-meta">{posting.stipend_disclosed && posting.stipend_inr_month !== null
        ? `₹${posting.stipend_inr_month.toLocaleString("en-IN")}/month` : "Not stated"} · {posting.duration && !/^[-\s]*0(?:\D|$)/.test(posting.duration) ? posting.duration : "Duration not stated"}</span>
      <span className="match-percent">{Math.round(posting.match_score)}% match</span>
    </button>
    <div className="job-icons">
      <Button className="icon-button" disabled={busy} aria-label={posting.saved ? "Unsave" : "Save"} aria-pressed={posting.saved} title={posting.saved ? "Unsave" : "Save"} onClick={() => action({ saved: !posting.saved })}>
        <svg viewBox="0 0 24 24" width="19" height="19" fill={posting.saved ? "currentColor" : "none"} stroke="currentColor" strokeWidth="1.6" aria-hidden="true"><path d="M6 3h12v18l-6-4-6 4z"/></svg>
      </Button>
      <Button className="icon-button" disabled={busy} aria-label={posting.hidden ? "Unhide" : "Hide"} aria-pressed={posting.hidden} title={posting.hidden ? "Unhide" : "Hide"} onClick={() => action({ hidden: !posting.hidden })}>
        <svg viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true"><path d="m4 4 16 16M3 12s3-6 9-6 9 6 9 6-3 6-9 6-9-6-9-6"/><path d="M10 10a3 3 0 0 0 4 4"/></svg>
      </Button>
    </div>
  </article>;
}
