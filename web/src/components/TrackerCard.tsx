"use client";

import { FormEvent, useEffect, useState } from "react";
import { Resume, TrackerCard as TrackerCardData, TrackerCardPatch, TrackerStatus } from "@/lib/api";

interface TrackerCardProps {
  card: TrackerCardData;
  resumes: Resume[];
  columnSize: number;
  disabled: boolean;
  onMove: (cardId: string, status: TrackerStatus, position?: number) => void;
  onUpdate: (cardId: string, patch: TrackerCardPatch) => Promise<void>;
  onDragStart: (cardId: string) => void;
  onDrop: (cardId: string, status: TrackerStatus, position: number) => void;
}

interface CardDraft {
  notes: string;
  resumeId: string;
  appliedAt: string;
  nextStepAt: string;
}

function draftFromCard(card: TrackerCardData): CardDraft {
  return {
    notes: card.notes ?? "",
    resumeId: card.resume_id ?? "",
    appliedAt: card.applied_at ?? "",
    nextStepAt: card.next_step_at ?? "",
  };
}

export default function TrackerCard({
  card,
  resumes,
  columnSize,
  disabled,
  onMove,
  onUpdate,
  onDragStart,
  onDrop,
}: TrackerCardProps) {
  const [draft, setDraft] = useState(() => draftFromCard(card));

  useEffect(() => {
    setDraft(draftFromCard(card));
  }, [card]);

  async function saveDetails(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    await onUpdate(card.id, {
      notes: draft.notes.trim() || null,
      resume_id: draft.resumeId || null,
      applied_at: draft.appliedAt || null,
      next_step_at: draft.nextStepAt || null,
    });
  }

  return (
    <article
      draggable
      onDragStart={(event) => {
        event.dataTransfer.effectAllowed = "move";
        event.dataTransfer.setData("text/plain", card.id);
        onDragStart(card.id);
      }}
      onDragOver={(event) => event.preventDefault()}
      onDrop={(event) => {
        event.preventDefault();
        event.stopPropagation();
        const draggedId = event.dataTransfer.getData("text/plain");
        if (draggedId && draggedId !== card.id) {
          onDrop(draggedId, card.status, card.position);
        }
      }}
      className="rounded-lg border border-slate-200 bg-white p-3 shadow-sm"
    >
      <p className="font-semibold text-slate-900">{card.title}</p>
      <p className="mt-1 text-sm text-slate-700">
        {card.company} · {card.location}
      </p>
      {card.deadline && (
        <p className="mt-1 text-xs text-slate-600">Deadline: {card.deadline}</p>
      )}
      {card.url && (
        <a
          href={card.url}
          target="_blank"
          rel="noopener noreferrer"
          className="mt-2 inline-block text-sm font-medium text-indigo-600"
        >
          Original posting
        </a>
      )}
      {card.fit_note_claims && card.fit_note_claims.length > 0 && (
        <section
          aria-label={`Reviewed fit note for ${card.title}`}
          className="mt-3 space-y-2 rounded-md bg-indigo-50 p-3"
        >
          <h3 className="text-sm font-semibold text-slate-800">Reviewed fit note</h3>
          <ul className="space-y-2 text-sm text-slate-700">
            {card.fit_note_claims.map((claim, index) => (
              <li key={`${claim.source_chunk_ids.join("-")}-${index}`}>
                <p>{claim.text}</p>
                <p className="text-xs text-slate-500">
                  {claim.requirement ? `${claim.requirement} · ` : ""}
                  Source: {claim.source_chunk_ids.join(", ")}
                </p>
              </li>
            ))}
          </ul>
          {card.resume_emphasis && card.resume_emphasis.length > 0 && (
            <div>
              <h4 className="text-xs font-semibold text-slate-700">Resume bullet emphasis</h4>
              <ul className="list-disc space-y-1 pl-5 text-sm text-slate-700">
                {card.resume_emphasis.map((claim, index) => (
                  <li key={`${claim.source_chunk_ids.join("-")}-${index}`}>
                    {claim.text}
                    <span className="block text-xs text-slate-500">
                      Source: {claim.source_chunk_ids.join(", ")}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          )}
          {card.draft_reviewed_at && (
            <p className="text-xs text-slate-500">
              Reviewed {new Date(card.draft_reviewed_at).toLocaleDateString()}
            </p>
          )}
        </section>
      )}

      <div className="mt-3 flex flex-wrap items-center gap-2">
        <label className="text-xs font-medium text-slate-700">
          Move to
          <select
            aria-label={`Move to status for ${card.title}`}
            value=""
            disabled={disabled || card.allowed_transitions.length === 0}
            onChange={(event) => {
              const status = card.allowed_transitions.find(
                (allowedStatus) => allowedStatus === event.target.value,
              );
              if (status) onMove(card.id, status);
            }}
            className="ml-2 rounded border border-slate-300 bg-white px-2 py-1 text-xs"
          >
            <option value="" disabled>
              Select status
            </option>
            {card.allowed_transitions.map((status) => (
              <option key={status} value={status}>
                {status}
              </option>
            ))}
          </select>
        </label>
        <button
          type="button"
          aria-label={`Move ${card.title} up`}
          disabled={disabled || card.position === 0}
          onClick={() => onMove(card.id, card.status, card.position - 1)}
          className="rounded border border-slate-300 px-2 py-1 text-xs disabled:opacity-40"
        >
          Move up
        </button>
        <button
          type="button"
          aria-label={`Move ${card.title} down`}
          disabled={disabled || card.position >= columnSize - 1}
          onClick={() => onMove(card.id, card.status, card.position + 1)}
          className="rounded border border-slate-300 px-2 py-1 text-xs disabled:opacity-40"
        >
          Move down
        </button>
      </div>

      <form onSubmit={saveDetails} className="mt-3 space-y-2 border-t border-slate-100 pt-3">
        {card.notes && (
          <p className="whitespace-pre-wrap break-words text-sm text-slate-700">{card.notes}</p>
        )}
        <label className="block text-xs font-medium text-slate-700">
          Notes
          <textarea
            maxLength={4000}
            value={draft.notes}
            onChange={(event) => setDraft({ ...draft, notes: event.target.value })}
            className="mt-1 block w-full rounded border border-slate-300 p-2 text-sm"
            rows={3}
          />
        </label>
        <label className="block text-xs font-medium text-slate-700">
          Resume used
          <select
            value={draft.resumeId}
            onChange={(event) => setDraft({ ...draft, resumeId: event.target.value })}
            className="mt-1 block w-full rounded border border-slate-300 bg-white p-2 text-sm"
          >
            <option value="">No resume selected</option>
            {resumes.map((resume) => (
              <option key={resume.id} value={resume.id}>
                {resume.label}
              </option>
            ))}
          </select>
        </label>
        <div className="grid grid-cols-2 gap-2">
          <label className="text-xs font-medium text-slate-700">
            Applied date
            <input
              type="date"
              value={draft.appliedAt}
              onChange={(event) => setDraft({ ...draft, appliedAt: event.target.value })}
              className="mt-1 block w-full rounded border border-slate-300 p-2 text-sm"
            />
          </label>
          <label className="text-xs font-medium text-slate-700">
            Next-step date
            <input
              type="date"
              value={draft.nextStepAt}
              onChange={(event) => setDraft({ ...draft, nextStepAt: event.target.value })}
              className="mt-1 block w-full rounded border border-slate-300 p-2 text-sm"
            />
          </label>
        </div>
        <button
          type="submit"
          disabled={disabled}
          className="rounded-md bg-slate-800 px-3 py-1.5 text-sm font-medium text-white disabled:opacity-50"
        >
          Save card details
        </button>
      </form>
    </article>
  );
}
