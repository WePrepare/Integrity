/** Spec 6.10 and 15.4: the limits are shown with the claims, never folded away. */

import { Card } from "@ai/core";

import type { Attestation } from "../types";
import { BAND_LABEL } from "../words";

const List = ({ title, items }: { title: string; items: string[] }) => (
  <div>
    <h3 className="text-sm font-semibold text-ink">{title}</h3>
    <ul className="mt-1 list-disc space-y-1 pl-5 text-sm text-ink-soft">
      {items.map((t) => (
        <li key={t}>{t}</li>
      ))}
    </ul>
  </div>
);

export function AttestationView({ attestation }: { attestation: Attestation }) {
  return (
    <Card title="Summary for your placement cell" eyebrow={BAND_LABEL[attestation.band]}>
      <div className="grid gap-4 sm:grid-cols-2">
        <List title="What we can say" items={attestation.can_assert} />
        <List title="What we cannot say" items={attestation.cannot_assert} />
      </div>
    </Card>
  );
}
