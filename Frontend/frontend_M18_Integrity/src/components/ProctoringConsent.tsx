/** FR-18.2. It lists only what this build watches: a consent screen that over-claims is not informed consent. */

import { Button, Card } from "@ai/core";

export function ProctoringConsent({
  pasteWatched,
  onAccept,
  onDecline,
}: {
  pasteWatched: boolean;
  onAccept: () => void;
  onDecline: () => void;
}) {
  const rows: [string, string][] = [
    [
      "What's recorded",
      `Whether this window stays in front, and for how long it is not${pasteWatched ? ", and code pasted into the editor" : ""}. No camera, no microphone.`,
    ],
    ["What happens", "Anything unusual is shown to you with the evidence, and you can contest it. Nothing is decided automatically."],
    ["Who sees it", "You, and your placement cell."],
  ];
  return (
    <div className="mx-auto w-full max-w-xl px-6 py-8">
      <Card title="This session is proctored">
        <p className="text-ink-soft">Your placement cell has asked for this one to be monitored.</p>
        <dl className="mt-4 space-y-3">
          {rows.map(([term, text]) => (
            <div key={term}>
              <dt className="text-sm font-semibold text-ink">{term}</dt>
              <dd className="text-ink-soft">{text}</dd>
            </div>
          ))}
        </dl>
        <div className="mt-6 flex flex-wrap gap-3">
          <Button onClick={onAccept}>I understand, start</Button>
          <Button variant="secondary" onClick={onDecline}>
            Not now
          </Button>
        </div>
      </Card>
    </div>
  );
}
