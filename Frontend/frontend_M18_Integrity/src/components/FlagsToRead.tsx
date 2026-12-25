/** The flags whose card tells the student "A person will read this": this is where that person reads them. */

import { Card, ErrorNote } from "@ai/core";

import type { ToRead } from "../types";
import { BAND_LABEL, clock, when } from "../words";

export function FlagsToRead({ items, failed, onRetry }: { items: ToRead[] | undefined; failed: boolean; onRetry: () => void }) {
  if (failed) return <ErrorNote message="The flags to read could not be loaded." onRetry={onRetry} />;
  if (!items?.length) return null;
  return (
    <Card title="Flags to read" eyebrow="Proctored sessions">
      <p className="text-sm text-ink-soft">
        Nothing to decide here. A flag changes only when the student contests it, and no score depends on it.
      </p>
      <ul className="mt-3 divide-y divide-line">
        {items.map((s) => (
          <li key={s.session_id} className="py-3">
            <p className="text-sm text-ink-soft">
              {when(s.created_at)} · {BAND_LABEL[s.band]}
            </p>
            <ul className="text-ink">
              {s.signals.flatMap((f) => f.evidence.map((e, i) => <li key={`${f.id}-${i}`}>{clock(f.at_ms)} · {e.description}</li>))}
            </ul>
          </li>
        ))}
      </ul>
    </Card>
  );
}
