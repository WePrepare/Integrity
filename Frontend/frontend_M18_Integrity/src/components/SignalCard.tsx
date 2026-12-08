/** FR-18.16 and 18.17: what, when, the evidence, what was done, the outcome, and one tap to contest it. */

import { useId, useState } from "react";

import { Button, Card } from "@ai/core";

import type { Appeal, Mode, Signal } from "../types";
import { ACTION_LABEL, APPEAL_LABEL, MAX_STATEMENT_CHARS, OUTCOME_LABEL, clock, when } from "../words";

function AppealForm({ onSend, onCancel, busy }: { onSend: (text: string) => void; onCancel: () => void; busy: boolean }) {
  const [text, setText] = useState("");
  const id = useId();
  return (
    <form
      className="mt-3"
      onSubmit={(e) => {
        e.preventDefault();
        if (text.trim()) onSend(text.trim());
      }}
    >
      <label htmlFor={id} className="text-sm font-semibold text-ink">
        What happened?
      </label>
      <textarea
        id={id}
        autoFocus
        required
        rows={3}
        maxLength={MAX_STATEMENT_CHARS}
        value={text}
        onChange={(e) => setText(e.target.value)}
        className="mt-1 w-full rounded-lg border border-line bg-surface p-2 text-ink"
      />
      <p className="text-sm text-ink-soft">A person reads this within two working days. Contesting a flag costs you nothing.</p>
      <div className="mt-2 flex gap-2">
        <Button type="submit" size="sm" disabled={busy || !text.trim()}>
          {busy ? "Sending" : "Send to a reviewer"}
        </Button>
        <Button type="button" size="sm" variant="ghost" onClick={onCancel}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

export function SignalCard({
  signal,
  mode,
  appeal,
  onAppeal,
  busy = false,
  error,
}: {
  signal: Signal;
  mode: Mode;
  appeal?: Appeal;
  onAppeal: (statement: string) => void;
  busy?: boolean;
  error?: string;
}) {
  const [writing, setWriting] = useState(false);
  const canAppeal = mode === "proctored" && !appeal && signal.resolution !== "appealed";
  return (
    <Card title={`At ${clock(signal.at_ms)}`}>
      <ul className="text-ink">
        {signal.evidence.map((e, i) => (
          <li key={i}>{e.description}</li>
        ))}
      </ul>
      <p className="mt-2 text-sm text-ink-soft">What we did: {ACTION_LABEL[signal.action_taken]}</p>
      {signal.resolution && <p className="text-sm text-ink-soft">Outcome: {OUTCOME_LABEL[signal.resolution]}</p>}
      {appeal && (
        <div className="mt-3 rounded-lg border border-line p-3 text-sm">
          <p className="text-ink">You wrote: {appeal.statement}</p>
          <p className="mt-1 font-semibold text-ink">
            {APPEAL_LABEL[appeal.status]}
            {appeal.status === "pending" && `, due by ${when(appeal.due_by)}`}
          </p>
          {appeal.reviewer_note && <p className="mt-1 text-ink">Reviewer's note: {appeal.reviewer_note}</p>}
        </div>
      )}
      {canAppeal &&
        (writing ? (
          <AppealForm onSend={onAppeal} onCancel={() => setWriting(false)} busy={busy} />
        ) : (
          <div className="mt-3">
            <Button size="sm" variant="secondary" onClick={() => setWriting(true)}>
              Does this look wrong?
            </Button>
          </div>
        ))}
      {error && (
        <p role="alert" className="mt-2 text-sm text-red-700">
          {error}
        </p>
      )}
    </Card>
  );
}
