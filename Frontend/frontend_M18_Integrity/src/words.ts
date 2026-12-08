/** Every phrase that turns a server value into something a student reads. Neutral: facts, no verdicts (spec 8). */

import type { Action, Appeal, Band, Mode, Resolution } from "./types";

export const MIN_NOTE_CHARS = 20;
export const MAX_STATEMENT_CHARS = 2000;

export const MODE_LABEL: Record<Mode, string> = {
  practice: "Practice",
  self_assessed: "Self-check",
  proctored: "Proctored",
};

export const BAND_LABEL: Record<Band, string> = {
  clean: "Nothing that stands out",
  minor_anomalies: "A few small things",
  review_recommended: "Worth a second look",
  strong_anomalies: "Several things to look at",
};

export const ACTION_LABEL: Record<Action, string> = {
  none: "Nothing.",
  noted: "Noted.",
  re_probe_scheduled: "A follow-up question was planned.",
  human_review: "A person will read this.",
};

export const OUTCOME_LABEL: Record<Resolution, string> = {
  open: "Open.",
  cleared_by_reprobe: "Cleared by your follow-up answer.",
  upheld: "A reviewer kept this flag.",
  dismissed: "A reviewer removed this flag.",
  appealed: "You contested this; no decision yet.",
};

export const APPEAL_LABEL: Record<Appeal["status"], string> = {
  pending: "Waiting for a reviewer",
  upheld: "A reviewer agreed with you",
  dismissed: "A reviewer kept the flag",
};

/** The server's words are about the APPEAL: `upheld` means the student was right (appeals.py). */
export const REVIEW_CHOICES = [
  { outcome: "upheld", label: "The student is right: remove the flag" },
  { outcome: "dismissed", label: "Keep the flag" },
] as const;

export const noteOk = (note: string) => note.trim().length >= MIN_NOTE_CHARS;

/** Minutes and seconds from the start of the session. */
export function clock(ms: number): string {
  const total = Math.floor(ms / 1000);
  const two = (n: number) => String(n).padStart(2, "0");
  return `${two(Math.floor(total / 60))}:${two(total % 60)}`;
}

export const when = (iso: string) => new Date(iso).toLocaleString();
