"use client";

import { TrackerCard as TrackerCardData, TrackerStatus } from "@/lib/api";

interface TrackerCardProps {
  card: TrackerCardData;
  disabled: boolean;
  onOpen: (cardId: string) => void;
  onDragStart: (cardId: string) => void;
  onDrop: (cardId: string, status: TrackerStatus, position: number) => void;
}

export default function TrackerCard({ card, disabled, onOpen, onDragStart, onDrop }: TrackerCardProps) {
  return (
    <article
      draggable={!disabled}
      className="track-card"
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
        if (draggedId && draggedId !== card.id) onDrop(draggedId, card.status, card.position);
      }}
    >
      <button type="button" className="track-open" aria-label={`Open ${card.title} at ${card.company}`} onClick={() => onOpen(card.id)}>
        <span className="track-title">{card.title}</span>
        <span className="track-meta">{card.company}</span>
        {card.location && <span className="track-meta">{card.location}</span>}
        {card.deadline && <span className="track-meta">Apply by {card.deadline}</span>}
      </button>
    </article>
  );
}
