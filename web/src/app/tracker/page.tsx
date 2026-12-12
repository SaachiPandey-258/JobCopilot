"use client";
import { Button, Input, ErrorState, LoadingState, EmptyState } from "@/components/ui";

import { FormEvent, useCallback, useEffect, useState } from "react";
import TrackerCardView from "@/components/TrackerCard";
import TrackerDrawer from "@/components/TrackerDrawer";
import {
  createTrackerCard,
  getTrackerConfig,
  listResumes,
  listTrackerCards,
  Resume,
  TrackerCard,
  TrackerCardInput,
  TrackerCardPatch,
  TrackerConfig,
  TrackerStatus,
  updateTrackerCard,
} from "@/lib/api";

const EMPTY_MANUAL_CARD: TrackerCardInput = {
  title: "",
  company: "",
  location: "",
  status: "Saved",
};

function orderCards(cards: TrackerCard[], statuses: TrackerStatus[]): TrackerCard[] {
  const order = new Map(statuses.map((status, index) => [status, index]));
  return [...cards].sort(
    (left, right) =>
      (order.get(left.status) ?? 0) - (order.get(right.status) ?? 0) ||
      left.position - right.position,
  );
}

function optimisticMove(
  cards: TrackerCard[],
  cardId: string,
  targetStatus: TrackerStatus,
  targetPosition?: number,
): TrackerCard[] {
  const moving = cards.find((card) => card.id === cardId);
  if (!moving) return cards;
  if (moving.status === targetStatus && targetPosition === undefined) return cards;

  const sourceStatus = moving.status;
  const sourceColumn = cards
    .filter((card) => card.status === sourceStatus && card.id !== cardId)
    .sort((left, right) => left.position - right.position);
  const targetColumn =
    sourceStatus === targetStatus
      ? sourceColumn
      : cards
          .filter((card) => card.status === targetStatus)
          .sort((left, right) => left.position - right.position);
  const position = Math.min(targetPosition ?? targetColumn.length, targetColumn.length);
  targetColumn.splice(position, 0, { ...moving, status: targetStatus });

  const byId = new Map<string, TrackerCard>();
  sourceColumn.forEach((card, index) => byId.set(card.id, { ...card, position: index }));
  targetColumn.forEach((card, index) => byId.set(card.id, { ...card, position: index }));
  return cards.map((card) => byId.get(card.id) ?? card);
}

export default function TrackerPage() {
  const [config, setConfig] = useState<TrackerConfig | null>(null);
  const [cards, setCards] = useState<TrackerCard[]>([]);
  const [resumes, setResumes] = useState<Resume[]>([]);
  const [openId, setOpenId] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [manualCard, setManualCard] = useState<TrackerCardInput>(EMPTY_MANUAL_CARD);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [draggedCardId, setDraggedCardId] = useState<string | null>(null);

  const loadBoard = useCallback(async () => {
    setError("");
    setLoading(true);
    try {
      const [nextConfig, nextCards, nextResumes] = await Promise.all([
        getTrackerConfig(),
        listTrackerCards(),
        listResumes(),
      ]);
      setConfig(nextConfig);
      setCards(orderCards(nextCards, nextConfig.statuses));
      setResumes(nextResumes);
    } catch (loadError) {
      setError((loadError as Error).message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadBoard();
  }, [loadBoard]);

  async function moveCard(
    cardId: string,
    targetStatus: TrackerStatus,
    targetPosition?: number,
  ) {
    const current = cards.find((card) => card.id === cardId);
    if (!current || busy) return;
    if (
      current.status !== targetStatus &&
      !current.allowed_transitions.includes(targetStatus)
    ) {
      setError(`Moving from ${current.status} to ${targetStatus} is not allowed.`);
      return;
    }

    const previousCards = cards;
    setError("");
    setBusy(true);
    setCards((currentCards) =>
      optimisticMove(currentCards, cardId, targetStatus, targetPosition),
    );
    try {
      const updated = await updateTrackerCard(cardId, {
        status: targetStatus,
        ...(targetPosition === undefined ? {} : { position: targetPosition }),
      });
      setCards((currentCards) =>
        orderCards(
          currentCards.map((card) => (card.id === cardId ? updated : card)),
          config?.statuses ?? [],
        ),
      );
    } catch (updateError) {
      setCards(previousCards);
      setError((updateError as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function updateCard(cardId: string, patch: TrackerCardPatch) {
    if (busy) return;
    const previousCards = cards;
    setError("");
    setBusy(true);
    setCards((currentCards) =>
      currentCards.map((card) => (card.id === cardId ? { ...card, ...patch } : card)),
    );
    try {
      const updated = await updateTrackerCard(cardId, patch);
      setCards((currentCards) =>
        currentCards.map((card) => (card.id === cardId ? updated : card)),
      );
    } catch (updateError) {
      setCards(previousCards);
      setError((updateError as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function addManualCard(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || !config) return;
    const previousCards = cards;
    const status = manualCard.status ?? "Saved";
    const position = cards.filter((card) => card.status === status).length;
    const temporaryId = `pending-${Date.now()}`;
    const now = new Date().toISOString();
    const optimisticCard: TrackerCard = {
      id: temporaryId,
      internship_id: null,
      title: manualCard.title,
      company: manualCard.company,
      location: manualCard.location,
      deadline: manualCard.deadline ?? null,
      url: manualCard.url ?? null,
      status,
      position,
      notes: manualCard.notes ?? null,
      resume_id: manualCard.resume_id ?? null,
      applied_at: manualCard.applied_at ?? null,
      next_step_at: manualCard.next_step_at ?? null,
      fit_note_claims: null,
      resume_emphasis: null,
      draft_reviewed_at: null,
      created_at: now,
      updated_at: now,
      allowed_transitions: config.transitions[status],
    };
    setBusy(true);
    setError("");
    setCards(orderCards([...cards, optimisticCard], config.statuses));
    try {
      const created = await createTrackerCard(manualCard);
      setCards((currentCards) =>
        orderCards(
          currentCards.map((card) => (card.id === temporaryId ? created : card)),
          config.statuses,
        ),
      );
      setManualCard(EMPTY_MANUAL_CARD);
      setAdding(false);
    } catch (createError) {
      setCards(previousCards);
      setError((createError as Error).message);
    } finally {
      setBusy(false);
    }
  }

  if (loading) {
    return <main id="main-content" tabIndex={-1} className="track-page"><LoadingState label="Loading your applications…" /></main>;
  }

  const open = cards.find((card) => card.id === openId) ?? null;

  return (
    <main id="main-content" tabIndex={-1} className="track-page">
      <header className="track-head">
        <h1>Your applications</h1>
        <Button className="primary-button" onClick={() => setAdding(true)}>+ Add</Button>
      </header>

      {error && <ErrorState message={error} onRetry={() => void loadBoard()} />}
      {!error && cards.length === 0 && <EmptyState>No applications yet. Save an internship or use + Add for one you found elsewhere.</EmptyState>}

      <section aria-label="Application board" className="track-board">
        {config?.statuses.map((status) => {
          const columnCards = cards
            .filter((card) => card.status === status)
            .sort((left, right) => left.position - right.position);
          return (
            <div
              key={status}
              aria-label={`${status} column`}
              className="track-col"
              onDragOver={(event) => event.preventDefault()}
              onDrop={(event) => {
                event.preventDefault();
                const draggedId = event.dataTransfer.getData("text/plain") || draggedCardId;
                if (draggedId) void moveCard(draggedId, status);
                setDraggedCardId(null);
              }}
            >
              <h2>{status}<span>{columnCards.length}</span></h2>
              {columnCards.map((card) => (
                <TrackerCardView
                  key={card.id}
                  card={card}
                  disabled={busy || card.id.startsWith("pending-")}
                  onOpen={setOpenId}
                  onDragStart={setDraggedCardId}
                  onDrop={(id, target, position) => {
                    void moveCard(id, target, position);
                    setDraggedCardId(null);
                  }}
                />
              ))}
              {columnCards.length === 0 && <p className="track-empty">Drop a card here</p>}
            </div>
          );
        })}
      </section>

      {open && (
        <TrackerDrawer
          key={open.id}
          card={open}
          resumes={resumes}
          busy={busy}
          onClose={() => setOpenId(null)}
          onStatus={(status) => void moveCard(open.id, status)}
          onSave={(patch) => updateCard(open.id, patch)}
        />
      )}

      {adding && (
        <div className="detail-backdrop" onClick={() => setAdding(false)}>
          <section
            role="dialog"
            aria-modal="true"
            aria-label="Add an application"
            className="job-detail track-drawer"
            onClick={(event) => event.stopPropagation()}
            onKeyDown={(event) => { if (event.key === "Escape") setAdding(false); }}
          >
            <Button autoFocus onClick={() => setAdding(false)}>Close</Button>
            <h2>Add an application</h2>
            <form onSubmit={addManualCard} className="add-form">
              <label>Job title
                <Input required maxLength={200} value={manualCard.title} onChange={(event) => setManualCard({ ...manualCard, title: event.target.value })} />
              </label>
              <label>Company
                <Input required maxLength={200} value={manualCard.company} onChange={(event) => setManualCard({ ...manualCard, company: event.target.value })} />
              </label>
              <label>Location
                <Input required maxLength={200} value={manualCard.location} onChange={(event) => setManualCard({ ...manualCard, location: event.target.value })} />
              </label>
              <label>Link to the posting (optional)
                <Input type="url" maxLength={1000} value={manualCard.url ?? ""} onChange={(event) => setManualCard({ ...manualCard, url: event.target.value || null })} />
              </label>
              <label>Status
                <select value={manualCard.status ?? "Saved"} onChange={(event) => {
                  const selected = config?.statuses.find((value) => value === event.target.value);
                  if (selected) setManualCard({ ...manualCard, status: selected });
                }}>
                  {config?.statuses.map((status) => <option key={status} value={status}>{status}</option>)}
                </select>
              </label>
              <Button type="submit" className="primary-button" disabled={busy}>Add</Button>
            </form>
          </section>
        </div>
      )}
    </main>
  );
}
