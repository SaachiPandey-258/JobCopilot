"use client";

import { FormEvent, useState } from "react";
import { Button } from "@/components/ui";
import { Resume, TrackerCard, TrackerCardPatch, TrackerStatus } from "@/lib/api";

interface Props {
  card: TrackerCard;
  resumes: Resume[];
  busy: boolean;
  onClose: () => void;
  onStatus: (status: TrackerStatus) => void;
  onSave: (patch: TrackerCardPatch) => Promise<void>;
}

export default function TrackerDrawer({ card, resumes, busy, onClose, onStatus, onSave }: Props) {
  const [notes, setNotes] = useState(card.notes ?? "");
  const [resumeId, setResumeId] = useState(card.resume_id ?? "");
  const [appliedAt, setAppliedAt] = useState(card.applied_at ?? "");
  const [nextStepAt, setNextStepAt] = useState(card.next_step_at ?? "");
  const claims = card.fit_note_claims ?? [];

  async function submit(event: FormEvent) {
    event.preventDefault();
    await onSave({
      notes: notes.trim() || null,
      resume_id: resumeId || null,
      applied_at: appliedAt || null,
      next_step_at: nextStepAt || null,
    });
  }

  return (
    <div className="detail-backdrop" onClick={onClose}>
      <section
        role="dialog"
        aria-modal="true"
        aria-label={`${card.title} details`}
        className="job-detail track-drawer"
        onClick={(event) => event.stopPropagation()}
        onKeyDown={(event) => {
          if (event.key === "Escape") onClose();
        }}
      >
        <Button autoFocus onClick={onClose}>Close</Button>
        <h2>{card.title}</h2>
        <p className="detail-company">{card.company}{card.location ? ` · ${card.location}` : ""}</p>
        {card.deadline && <p className="detail-facts">Apply by {card.deadline}</p>}
        {card.url && <p><a href={card.url} target="_blank" rel="noopener noreferrer" className="apply-link">Open posting</a></p>}

        <form onSubmit={(event) => void submit(event)} className="drawer-form">
          <label>Status
            <select value={card.status} disabled={busy} onChange={(event) => {
              const next = card.allowed_transitions.find((status) => status === event.target.value);
              if (next) onStatus(next);
            }}>
              <option value={card.status}>{card.status}</option>
              {card.allowed_transitions.map((status) => <option key={status} value={status}>{status}</option>)}
            </select>
          </label>
          <label>Notes
            <textarea maxLength={4000} rows={4} value={notes} onChange={(event) => setNotes(event.target.value)} />
          </label>
          <label>Resume used
            <select value={resumeId} onChange={(event) => setResumeId(event.target.value)}>
              <option value="">Not chosen</option>
              {resumes.map((resume) => <option key={resume.id} value={resume.id}>{resume.label}</option>)}
            </select>
          </label>
          <div className="drawer-dates">
            <label>Applied on<input type="date" value={appliedAt} onChange={(event) => setAppliedAt(event.target.value)} /></label>
            <label>Next step on<input type="date" value={nextStepAt} onChange={(event) => setNextStepAt(event.target.value)} /></label>
          </div>
          <Button type="submit" className="primary-button" disabled={busy}>Save changes</Button>
        </form>

        {claims.length > 0 && <section aria-label="Your note" className="drawer-note">
          <h3>Your note</h3>
          <ul>{claims.map((claim, index) => <li key={index}>{claim.text}</li>)}</ul>
        </section>}
      </section>
    </div>
  );
}
