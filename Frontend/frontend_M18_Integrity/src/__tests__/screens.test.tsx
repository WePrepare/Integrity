/** What the screens must say, and what they must never say. Rendered to a string: no browser needed to check words. */

import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { AttestationView } from "../components/AttestationView";
import { DeleteButtons } from "../components/DeleteButtons";
import { FlagsToRead } from "../components/FlagsToRead";
import { IntegritySession } from "../components/IntegritySession";
import { ProctoringConsent } from "../components/ProctoringConsent";
import { RecordingIndicator } from "../components/RecordingIndicator";
import { ReviewItem } from "../components/ReviewItem";
import { SignalCard } from "../components/SignalCard";
import type { Appeal, QueueItem, Signal } from "../types";
import { REVIEW_CHOICES, clock, noteOk } from "../words";

const nothing = () => {};
const FLAG: Signal = {
  id: "f1", kind: "focus_loss", at_ms: 134_000, duration_ms: 22_000, severity: "medium", quality_gated: false,
  evidence: [{ kind: "event_log", t_start_ms: 134_000, t_end_ms: 156_000, description: "This window was not in front for 22 seconds." }],
  action_taken: "noted", resolution: null,
};
const APPEAL: Appeal = {
  id: "a1", signal_id: "f1", statement: "A call came in.", status: "pending", reviewer_note: null,
  submitted_at: "2026-12-08T10:00:00+00:00", due_by: "2026-12-10T10:00:00+00:00", resolved_at: null,
};
const ITEM: QueueItem = {
  id: "a1", statement: "A call came in.", submitted_at: APPEAL.submitted_at, due_by: APPEAL.due_by, overdue: true,
  signal: FLAG, session_band: "minor_anomalies", other_signals: 2,
};

const consent = (paste: boolean) =>
  renderToStaticMarkup(<ProctoringConsent pasteWatched={paste} onAccept={nothing} onDecline={nothing} />);
const card = (over: Partial<Parameters<typeof SignalCard>[0]> = {}) =>
  renderToStaticMarkup(<SignalCard signal={FLAG} mode="proctored" onAppeal={nothing} {...over} />);

describe("the flags a person was asked to read", () => {
  it("shows the reviewer when, and the evidence, and asks for no verdict", () => {
    const html = renderToStaticMarkup(
      <FlagsToRead
        items={[{ session_id: "s1", created_at: APPEAL.submitted_at, band: "review_recommended", signals: [FLAG] }]}
        failed={false}
        onRetry={nothing}
      />,
    );
    expect(html).toContain("not in front for 22 seconds");
    expect(html).toContain("Nothing to decide here");
    expect(html).not.toContain("<button");
  });
});

describe("consent and the recording bar", () => {
  it("names only what is watched", () => {
    expect(consent(false)).toContain("No camera, no microphone");
    expect(consent(false)).not.toContain("pasted");
    expect(consent(true)).toContain("pasted");
    expect(consent(false)).toContain("Nothing is decided automatically");
  });

  it("says Recording, and what", () => {
    const html = renderToStaticMarkup(<RecordingIndicator pasteWatched={false} />);
    expect(html).toContain("Recording");
    expect(html).toContain("window focus only");
    expect(html).toContain('role="status"');
  });
});

describe("IntegritySession", () => {
  const wrapped = (mode: "practice" | "proctored") =>
    renderToStaticMarkup(
      <IntegritySession candidateId="c" mode={mode} onDecline={nothing}>
        <p>the question</p>
      </IntegritySession>,
    );

  it("shows consent, not the host's content, before a proctored session", () => {
    expect(wrapped("proctored")).toContain("This session is proctored");
    expect(wrapped("proctored")).not.toContain("the question");
  });

  it("adds nothing at all in practice", () => {
    expect(wrapped("practice")).toBe("<p>the question</p>");
  });
});

describe("SignalCard", () => {
  it("shows when, the evidence, what was done, and offers the appeal", () => {
    const html = card();
    for (const text of ["02:14", "not in front for 22 seconds", "Noted", "Does this look wrong?"]) expect(html).toContain(text);
  });

  it("offers no appeal on a self-check flag, or twice", () => {
    expect(card({ mode: "self_assessed" })).not.toContain("Does this look wrong?");
    const appealed = card({ signal: { ...FLAG, resolution: "appealed" }, appeal: APPEAL });
    expect(appealed).not.toContain("Does this look wrong?");
    expect(appealed).toContain("A call came in.");
    expect(appealed).toContain("Waiting for a reviewer");
  });

  it("gives the reviewer's note with the outcome", () => {
    const html = card({
      signal: { ...FLAG, resolution: "dismissed", action_taken: "none" },
      appeal: { ...APPEAL, status: "upheld", reviewer_note: "A short call is a fair reason." },
    });
    expect(html).toContain("A reviewer agreed with you");
    expect(html).toContain("A short call is a fair reason.");
  });
});

describe("review", () => {
  it("never shows a flag without the student's statement", () => {
    const html = renderToStaticMarkup(<ReviewItem item={ITEM} onResolve={nothing} />);
    expect(html).toContain("A call came in.");
    expect(html).toContain("not in front for 22 seconds");
    expect(html).toContain("Overdue");
    expect(html).toContain("2 other flags");
  });

  it("sends the server's word for each choice: upheld means the student was right", () => {
    expect(REVIEW_CHOICES.map((c) => [c.outcome, c.label])).toEqual([
      ["upheld", "The student is right: remove the flag"],
      ["dismissed", "Keep the flag"],
    ]);
    expect(noteOk("   too short   ")).toBe(false);
    expect(noteOk("A short call is a fair reason.")).toBe(true);
  });
});

describe("deleting a record", () => {
  it("puts 'Keep it' where 'Delete' was, so a double click cannot delete", () => {
    const html = renderToStaticMarkup(<DeleteButtons confirming busy={false} onAsk={nothing} onKeep={nothing} onDelete={nothing} />);
    expect(html.indexOf("Keep it")).toBeGreaterThan(-1);
    expect(html.indexOf("Keep it")).toBeLessThan(html.indexOf("Delete for good"));
  });
});

describe("words", () => {
  it("writes time from the start of the session", () => {
    expect([clock(0), clock(134_000), clock(3_723_000)]).toEqual(["00:00", "02:14", "62:03"]);
  });

  it("never scores or accuses", () => {
    const all = [
      consent(true),
      card(),
      renderToStaticMarkup(<ReviewItem item={ITEM} onResolve={nothing} />),
      renderToStaticMarkup(
        <AttestationView attestation={{ can_assert: ["x"], cannot_assert: ["y"], band: "strong_anomalies", issued_at: APPEAL.submitted_at }} />,
      ),
    ].join(" ");
    const text = all.replace(/<[^>]*>/g, " ");
    expect(text).not.toMatch(/score|cheat|\bfail|you left/i);
    expect(text).toContain("What we cannot say");
  });
});
