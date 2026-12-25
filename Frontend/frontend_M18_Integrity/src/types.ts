/** The wire shapes of M18's routes (models.py, router.py). No score field exists on any of them (FR-18.14). */

export type Mode = "practice" | "self_assessed" | "proctored";
export type Band = "clean" | "minor_anomalies" | "review_recommended" | "strong_anomalies";
export type Action = "none" | "noted" | "re_probe_scheduled" | "human_review";
export type Resolution = "open" | "cleared_by_reprobe" | "upheld" | "dismissed" | "appealed";

export interface Evidence {
  kind: string;
  t_start_ms: number;
  t_end_ms: number;
  description: string;
}

export interface Signal {
  id: string;
  kind: string;
  at_ms: number;
  duration_ms: number | null;
  severity: "info" | "low" | "medium" | "high";
  evidence: Evidence[];
  quality_gated: boolean;
  action_taken: Action;
  resolution: Resolution | null;
}

export interface SessionRecord {
  session_id: string;
  mode: Mode;
  signals: Signal[];
  band: Band;
}

export interface SessionSummary {
  session_id: string;
  mode: Mode;
  created_at: string;
  band: Band;
  flags: number;
}

export interface Attestation {
  can_assert: string[];
  cannot_assert: string[];
  band: Band;
  issued_at: string;
}

export interface Appeal {
  id: string;
  signal_id: string;
  statement: string;
  status: "pending" | "upheld" | "dismissed";
  reviewer_note: string | null;
  submitted_at: string;
  due_by: string;
  resolved_at: string | null;
}

/** A proctored session with flags marked "A person will read this". */
export interface ToRead {
  session_id: string;
  created_at: string;
  band: Band;
  signals: Signal[];
}

export interface QueueItem {
  id: string;
  statement: string;
  submitted_at: string;
  due_by: string;
  overdue: boolean;
  signal: Signal | null;
  session_band: Band;
  other_signals: number;
}
