/** Deleting takes two deliberate clicks: "Keep it" takes the first button's place, so a double click keeps. */

import { Button } from "@ai/core";

export function DeleteButtons({
  confirming,
  busy,
  onAsk,
  onKeep,
  onDelete,
}: {
  confirming: boolean;
  busy: boolean;
  onAsk: () => void;
  onKeep: () => void;
  onDelete: () => void;
}) {
  if (!confirming) {
    return (
      <Button size="sm" variant="secondary" onClick={onAsk}>
        Delete
      </Button>
    );
  }
  return (
    <>
      <Button size="sm" variant="secondary" onClick={onKeep}>
        Keep it
      </Button>
      <Button size="sm" disabled={busy} onClick={onDelete}>
        Delete for good
      </Button>
    </>
  );
}
