"""Response-latency anomaly against the student's OWN baseline (spec 6.3, FR-18.7, EC-18.7, EC-18.8). Pure.

A fast student answering fast is not suspicious, and a slow one answering slowly is not either: only a start that is
much later than their own usual for the same difficulty means anything, and even then it is a weak, low signal that
never escalates alone. Speed is never flagged (EC-18.7). With too little history there is no baseline, and no signal.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import sqrt
from uuid import UUID, uuid4

from .models import IntegrityEvidence, IntegritySignal

#: Spec table: needs at least 3 prior sessions or the signal is suppressed. The rest are [chosen].
MIN_PRIOR_SESSIONS = 3
MIN_SAMPLES = 3            # answers of this difficulty before a mean and spread mean anything
Z_FLAG = 2.5
SD_FLOOR_FRACTION = 0.25   # a student who is very regular must not make every small delay look huge
SD_FLOOR_MS = 1_000
LATENCY_CONFIDENCE = 0.4
MAX_TTFT_MS = 600_000


@dataclass(frozen=True)
class Baseline:
    mean_ms: float
    sd_ms: float
    samples: int
    sessions: int


def baseline_from(samples: list[int], sessions: int) -> Baseline | None:
    """`samples` are earlier start-delays at one difficulty; `sessions` the earlier sessions they came from."""
    if sessions < MIN_PRIOR_SESSIONS or len(samples) < MIN_SAMPLES:
        return None
    mean = sum(samples) / len(samples)
    sd = sqrt(sum((s - mean) ** 2 for s in samples) / (len(samples) - 1))
    return Baseline(mean, max(sd, mean * SD_FLOOR_FRACTION, SD_FLOOR_MS), len(samples), sessions)


def z_score(ttft_ms: int, b: Baseline) -> float:
    return (ttft_ms - b.mean_ms) / b.sd_ms


def latency_signal(session_id: UUID, turn_id: UUID | None, at_ms: int, ttft_ms: int, difficulty: str,
                   b: Baseline | None) -> IntegritySignal | None:
    if b is None or not 0 <= ttft_ms <= MAX_TTFT_MS:
        return None
    z = z_score(ttft_ms, b)
    if z <= Z_FLAG:                                     # quicker than usual is never a signal
        return None
    return IntegritySignal(
        id=uuid4(), session_id=session_id, turn_id=turn_id, kind="latency_anomaly", at_ms=at_ms, severity="low",
        confidence=LATENCY_CONFIDENCE,
        evidence=[IntegrityEvidence(
            kind="event_log", t_start_ms=max(0, at_ms - ttft_ms), t_end_ms=at_ms,
            description=(f"This answer started after {ttft_ms / 1000:.0f} seconds. For {difficulty} questions you "
                         f"usually start in about {b.mean_ms / 1000:.0f} seconds (from {b.samples} earlier answers in "
                         f"{b.sessions} sessions)."))],
        action_taken="noted")
