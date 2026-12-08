/** A plain page to be watched on: the self-check, and (standalone only) the preview of a proctored session. */

import { useState } from "react";
import { useNavigate } from "react-router-dom";

import { Button, Card, candidateIdOf, useSession } from "@ai/core";

import type { Mode } from "../types";
import { IntegritySession } from "./IntegritySession";

export function CheckPage({ mode }: { mode: Exclude<Mode, "practice"> }) {
  const cid = candidateIdOf(useSession());
  const go = useNavigate();
  const [ending, setEnding] = useState(false);
  if (!cid) return <p className="p-8 text-ink-soft">This is for students. Sign in as a student to start.</p>;

  return (
    <IntegritySession candidateId={cid} mode={mode} onDecline={() => go("/integrity")}>
      {(end) => (
        <div className="mx-auto w-full max-w-xl px-6 py-8">
          <Card title={mode === "proctored" ? "Proctored preview" : "Self-check"} eyebrow={mode === "proctored" ? "Preview" : "Only you see this"}>
            <p className="text-ink">
              This page is noticing whether it stays in front. Switch to another tab or window, wait a few seconds, then come back.
            </p>
            <div className="mt-4">
              <Button
                disabled={ending}
                onClick={async () => {
                  setEnding(true);
                  const done = await end();
                  if (done) go(`/integrity/sessions/${done.sessionId}`, { state: { unsent: !done.allSent } });
                }}
              >
                End and see report
              </Button>
            </div>
          </Card>
        </div>
      )}
    </IntegritySession>
  );
}
