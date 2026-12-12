"use client";
import { Button, Input, ErrorState, LoadingState, EmptyState } from "@/components/ui";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useState } from "react";
import TrackerCardView from "@/components/TrackerCard";
import {
  createTrackerCard,
  getTrackerConfig,
  getTrackerSummary,
  listResumes,
  listTrackerCards,
  Resume,
  TrackerCard,
  TrackerCardInput,
  TrackerCardPatch,
  TrackerConfig,
  TrackerStatus,
  TrackerSummary,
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
  const [summary, setSummary] = useState<TrackerSummary | null>(null);
  const [manualCard, setManualCard] = useState<TrackerCardInput>(EMPTY_MANUAL_CARD);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [draggedCardId, setDraggedCardId] = useState<string | null>(null);

  const loadBoard = useCallback(async () => {
    setError("");
    setLoading(true);
    try {
      const [nextConfig, nextCards, nextResumes, nextSummary] = await Promise.all([
        getTrackerConfig(),
        listTrackerCards(),
        listResumes(),
        getTrackerSummary(),
      ]);
      setConfig(nextConfig);
      setCards(orderCards(nextCards, nextConfig.statuses));
      setResumes(nextResumes);
      setSummary(nextSummary);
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
      void getTrackerSummary().then(setSummary).catch((refreshError: Error) => {
        setError(refreshError.message);
      });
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
      void getTrackerSummary().then(setSummary).catch((refreshError: Error) => {
        setError(refreshError.message);
      });
    } catch (createError) {
      setCards(previousCards);
      setError((createError as Error).message);
    } finally {
      setBusy(false);
    }
  }

  if (loading) {
    return <main id="main-content" tabIndex={-1} className="p-8 text-sm text-slate-600"><LoadingState label="Loading application tracker…" /></main>;
  }

  return (
    <main id="main-content" tabIndex={-1} className="min-h-[55vh] bg-slate-50 px-5 py-8">
      <header className="mx-auto mb-6 flex max-w-[1600px] items-center justify-between gap-4">
        <div>
          <p className="text-sm font-semibold text-indigo-600">M6 · Application tracker</p>
          <h1 className="text-2xl font-bold text-slate-900">Your applications</h1>
        </div>
        <div className="flex gap-4 text-sm">
          <Link href="/internships" className="font-medium text-indigo-700 hover:underline">
            Internship feed
          </Link>
          <Link href="/app" className="font-medium text-slate-700 hover:text-indigo-600">
            Dashboard
          </Link>
        </div>
      </header>

      <div className="mx-auto max-w-[1600px] space-y-5">
        {error && <ErrorState message={error} onRetry={() => void loadBoard()} />}

        {summary && (
          <section aria-label="Application summary" className="space-y-3">
            <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4 xl:grid-cols-7">
              {config?.statuses.map((status) => (
                <div key={status} className="rounded-lg border border-slate-200 bg-white p-3">
                  <p className="text-xs text-slate-500">{status}</p>
                  <p className="text-xl font-semibold text-slate-900">
                    {summary.counts[status] ?? 0}
                  </p>
                </div>
              ))}
            </div>
            <div className="flex flex-wrap gap-4 rounded-lg border border-slate-200 bg-white p-3 text-sm">
              <span className="font-semibold text-slate-700">Funnel</span>
              {summary.funnel.map((step) => (
                <span key={step.stage} className="text-slate-600">
                  {step.stage}: <strong className="text-slate-900">{step.count}</strong>
                </span>
              ))}
            </div>
          </section>
        )}

        <details className="rounded-lg border border-slate-200 bg-white p-4">
          <summary className="cursor-pointer font-semibold text-slate-800">
            Add a role found elsewhere
          </summary>
          <form onSubmit={addManualCard} className="mt-4 grid gap-3 md:grid-cols-3">
            <label className="text-sm">
              Job title
              <Input
                required
                maxLength={200}
                value={manualCard.title}
                onChange={(event) =>
                  setManualCard({ ...manualCard, title: event.target.value })
                }
                className="mt-1 block w-full rounded border border-slate-300 p-2"
              />
            </label>
            <label className="text-sm">
              Company
              <Input
                required
                maxLength={200}
                value={manualCard.company}
                onChange={(event) =>
                  setManualCard({ ...manualCard, company: event.target.value })
                }
                className="mt-1 block w-full rounded border border-slate-300 p-2"
              />
            </label>
            <label className="text-sm">
              Location
              <Input
                required
                maxLength={200}
                value={manualCard.location}
                onChange={(event) =>
                  setManualCard({ ...manualCard, location: event.target.value })
                }
                className="mt-1 block w-full rounded border border-slate-300 p-2"
              />
            </label>
            <label className="text-sm">
              Deadline
              <Input
                maxLength={100}
                value={manualCard.deadline ?? ""}
                onChange={(event) =>
                  setManualCard({ ...manualCard, deadline: event.target.value || null })
                }
                className="mt-1 block w-full rounded border border-slate-300 p-2"
              />
            </label>
            <label className="text-sm">
              Original posting URL
              <Input
                type="url"
                maxLength={1000}
                value={manualCard.url ?? ""}
                onChange={(event) =>
                  setManualCard({ ...manualCard, url: event.target.value || null })
                }
                className="mt-1 block w-full rounded border border-slate-300 p-2"
              />
            </label>
            <label className="text-sm">
              Start in column
              <select
                value={manualCard.status ?? "Saved"}
                onChange={(event) => {
                  const selected = config?.statuses.find(
                    (value) => value === event.target.value,
                  );
                  if (selected) setManualCard({ ...manualCard, status: selected });
                }}
                className="mt-1 block w-full rounded border border-slate-300 bg-white p-2"
              >
                {config?.statuses.map((status) => (
                  <option key={status} value={status}>
                    {status}
                  </option>
                ))}
              </select>
            </label>
            <label className="text-sm md:col-span-3">
              Notes
              <textarea
                maxLength={4000}
                value={manualCard.notes ?? ""}
                onChange={(event) =>
                  setManualCard({ ...manualCard, notes: event.target.value || null })
                }
                rows={3}
                className="mt-1 block w-full rounded border border-slate-300 p-2"
              />
            </label>
            <Button
              type="submit"
              disabled={busy}
              className="w-fit rounded-md bg-indigo-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
            >
              Add card
            </Button>
          </form>
        </details>

        {!error && cards.length === 0 && <EmptyState>No applications yet. Save an internship or add a role to get started.</EmptyState>}
        <section
          aria-label="Application board"
          className="grid auto-cols-[minmax(260px,1fr)] grid-flow-col gap-3 overflow-x-auto pb-4"
        >
          {config?.statuses.map((status) => {
            const columnCards = cards
              .filter((card) => card.status === status)
              .sort((left, right) => left.position - right.position);
            return (
              <div
                key={status}
                aria-label={`${status} column`}
                onDragOver={(event) => event.preventDefault()}
                onDrop={(event) => {
                  event.preventDefault();
                  const draggedId = event.dataTransfer.getData("text/plain") || draggedCardId;
                  if (draggedId) void moveCard(draggedId, status);
                  setDraggedCardId(null);
                }}
                className="min-h-48 rounded-xl border border-slate-200 bg-slate-100 p-3"
              >
                <h2 className="mb-3 flex items-center justify-between font-semibold text-slate-800">
                  {status}
                  <span className="rounded-full bg-white px-2 py-0.5 text-xs">
                    {columnCards.length}
                  </span>
                </h2>
                <div className="space-y-3">
                  {columnCards.map((card) => (
                    <TrackerCardView
                      key={card.id}
                      card={card}
                      resumes={resumes}
                      columnSize={columnCards.length}
                      disabled={busy || card.id.startsWith("pending-")}
                      onMove={moveCard}
                      onUpdate={updateCard}
                      onDragStart={setDraggedCardId}
                      onDrop={(id, target, position) => {
                        void moveCard(id, target, position);
                        setDraggedCardId(null);
                      }}
                    />
                  ))}
                  {columnCards.length === 0 && (
                    <p className="py-4 text-center text-xs text-slate-500">
                      Drop a card here
                    </p>
                  )}
                </div>
              </div>
            );
          })}
        </section>
      </div>
    </main>
  );
}
