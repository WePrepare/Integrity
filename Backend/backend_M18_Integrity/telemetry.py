"""Focus-loss signals from client blur/focus events (spec 6.3, FR-18.5).

A window losing focus is a fact, and a weak one: notifications, a calendar reminder or a second monitor do it (EC-18.3,
EC-18.4). So it is graded by duration, carries modest confidence, and never escalates alone (``escalation.py``).
A blur whose length is unknown is not turned into a signal: inventing a duration would be inventing evidence.
"""
from __future__ import annotations

from uuid import UUID, uuid4

from .models import IntegrityEvidence, IntegritySignal

#: Spec 6.3: info < 5 s, low 5-20 s, medium > 20 s. [chosen] edges, tuned on the false-positive suite.
LOW_FROM_MS = 5_000
MEDIUM_OVER_MS = 20_000
FOCUS_CONFIDENCE = 0.5


def focus_severity(duration_ms: int) -> str:
    if duration_ms > MEDIUM_OVER_MS:
        return "medium"
    if duration_ms >= LOW_FROM_MS:
        return "low"
    return "info"


def blur_durations(events: list[dict]) -> list[tuple[int, int]]:
    """(at_ms, duration_ms) for each blur whose length is known: given, or measured to the next focus in this batch."""
    ordered = sorted(events, key=lambda e: e["at_ms"])
    out: list[tuple[int, int]] = []
    for i, e in enumerate(ordered):
        if e["kind"] != "blur":
            continue
        d = e.get("duration_ms")
        if d is None:
            back = next((f for f in ordered[i + 1:] if f["kind"] == "focus"), None)
            d = back["at_ms"] - e["at_ms"] if back else None
        if d is not None and d >= 0:
            out.append((e["at_ms"], int(d)))
    return out


def focus_signals(session_id: UUID, events: list[dict]) -> list[IntegritySignal]:
    signals = []
    for at_ms, duration in blur_durations(events):
        seconds = duration / 1000
        signals.append(IntegritySignal(
            id=uuid4(), session_id=session_id, kind="focus_loss", at_ms=at_ms, duration_ms=duration,
            severity=focus_severity(duration),  # type: ignore[arg-type]
            confidence=FOCUS_CONFIDENCE,
            evidence=[IntegrityEvidence(
                kind="event_log", t_start_ms=at_ms, t_end_ms=at_ms + duration,
                description=f"This window was not in front for {seconds:.0f} seconds.")],
            action_taken="noted"))
    return signals
