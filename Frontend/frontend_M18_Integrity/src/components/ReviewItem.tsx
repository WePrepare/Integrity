/** One appeal for a reviewer. The flag and the student's statement are one card: neither is shown alone (spec 8). */

import { useId, useState } from "react";

import { Button, Card } from "@ai/core";

import type { QueueItem } from "../types";
import { BAND_LABEL, MIN_NOTE_CHARS, REVIEW_CHOICES, clock, noteOk, when } from "../words";

export function ReviewItem({
  item,
  onResolve,
  busy = false,
  error,
}: {
  item: QueueItem;
  onResolve: (outcome: "upheld" | "dismissed", note: string) => void;
  busy?: boolean;
  error?: string;
}) {
  const [note, setNote] = useState("");
  const id = useId();
  const others = `${item.other_signals} other flag${item.other_signals === 1 ? "" : "s"} in this session`;
  return (
    <Card
      title={item.signal ? `Flag at ${clock(item.signal.at_ms)}` : "Flag"}
      eyebrow={item.overdue ? "Overdue" : `Due by ${when(item.due_by)}`}
      meta={`${BAND_LABEL[item.session_band]} · ${others}`}
    >
      <h3 className="text-sm font-semibold text-ink">What was recorded</h3>
      <ul className="text-ink">{item.signal?.evidence.map((e, i) => <li key={i}>{e.description}</li>)}</ul>
      <h3 className="mt-3 text-sm font-semibold text-ink">What the student says</h3>
      <p className="text-ink">{item.statement}</p>
      <label htmlFor={id} className="mt-3 block text-sm font-semibold text-ink">
        Your reason (the student reads this, at least {MIN_NOTE_CHARS} characters)
      </label>
      <textarea
        id={id}
        rows={2}
        value={note}
        onChange={(e) => setNote(e.target.value)}
        className="mt-1 w-full rounded-lg border border-line bg-surface p-2 text-ink"
      />
      <div className="mt-2 flex flex-wrap gap-2">
        {REVIEW_CHOICES.map((c) => (
          <Button key={c.outcome} size="sm" variant="secondary" disabled={busy || !noteOk(note)} onClick={() => onResolve(c.outcome, note.trim())}>
            {c.label}
          </Button>
        ))}
      </div>
      {error && (
        <p role="alert" className="mt-2 text-sm text-red-700">
          {error}
        </p>
      )}
    </Card>
  );
}
