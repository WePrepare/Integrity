"""The primary signal: probe collapse (spec 6.2), and the re-probe that follows it (spec 6.8).

Fluent at depth 0 and empty at depth 2 is what a copied answer looks like. It is also what a memorised answer
from a prep site looks like, so severity stays ``medium`` and the first action is always a re-probe, never a verdict.
The input is this module's own shape; mapping M06's ladder onto ``ProbeLadderState`` is the adapter's job (TODO).
"""
from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID, uuid4

from .models import IntegrityEvidence, IntegritySignal

#: [chosen] starting values from the spec; tune on the false-positive suite (build day 14).
DEPTH0_FLUENT = 3.5
DEPTH2_EMPTY = 1.0
MAX_CONFIDENCE = 0.8
REPROBE_MIN_GAP, REPROBE_MAX_GAP = 2, 4      # turns later, never immediately: that would telegraph the check


@dataclass(frozen=True)
class Quote:
    """A stored span of the student's own answer. Evidence must point at real words."""
    turn_id: UUID
    text: str
    t_start_ms: int
    t_end_ms: int


@dataclass(frozen=True)
class ProbeLadderState:
    session_id: UUID
    concept: str
    depth_0_score: float
    depth_2_score: float
    depth_0: Quote
    depth_2: Quote
    at_turn: int                      # index of the depth-2 turn in the session


def detect_probe_collapse(ladder: ProbeLadderState) -> IntegritySignal | None:
    """Spec 6.2. Returns None unless depth 0 was fluent and depth 2 was empty; a gradual decline is honest."""
    if not (ladder.depth_0_score >= DEPTH0_FLUENT and ladder.depth_2_score <= DEPTH2_EMPTY):
        return None
    gap = ladder.depth_0_score - ladder.depth_2_score
    q0, q2 = ladder.depth_0, ladder.depth_2
    return IntegritySignal(
        id=uuid4(), session_id=ladder.session_id, turn_id=q2.turn_id, kind="probe_collapse",
        at_ms=q2.t_start_ms, duration_ms=q2.t_end_ms - q2.t_start_ms,
        severity="medium", confidence=min(MAX_CONFIDENCE, gap / 4),
        evidence=[
            IntegrityEvidence(kind="transcript_span", t_start_ms=q0.t_start_ms, t_end_ms=q0.t_end_ms,
                              description=f"Your answer on {ladder.concept}: “{q0.text}”"),
            IntegrityEvidence(kind="transcript_span", t_start_ms=q2.t_start_ms, t_end_ms=q2.t_end_ms,
                              description=f"Your answer to the deeper follow-up: “{q2.text}”"),
        ],
        action_taken="re_probe_scheduled", resolution="open",
    )


def reprobe_turn(signal_turn_index: int, pick: float) -> int:
    """Which turn to ask the variant on: N+2..N+4. ``pick`` in [0, 1) is injected so this stays deterministic."""
    span = REPROBE_MAX_GAP - REPROBE_MIN_GAP + 1
    return signal_turn_index + REPROBE_MIN_GAP + min(span - 1, int(pick * span))


def resolve_reprobe(signal: IntegritySignal, *, answered_well: bool) -> tuple[IntegritySignal, bool]:
    """Spec 6.8. Returns (updated signal, record_knowledge_gap).

    Answered well: cleared, severity drops to info. Answered poorly: the signal stands and the finding is also
    recorded as a genuine knowledge gap, which is useful to the student either way.
    """
    if answered_well:
        return signal.model_copy(update={"resolution": "cleared_by_reprobe", "severity": "info"}), False
    return signal.model_copy(update={"resolution": "open"}), True
