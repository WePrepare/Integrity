"""Reads and writes M18's rows. Every write path asks ``modes`` first; nothing here scores anything (FR-18.14)."""
from __future__ import annotations

import uuid

from ai_core.timeutil import utcnow
from sqlmodel import Session, delete, select

from . import modes
from .bands import band_for
from .escalation import escalating
from .models import IntegritySignal, SessionIntegrity
from .tables import M18Event, M18Session, M18Signal


class ConsentRequired(Exception):
    """A proctored session cannot start, and nothing is kept, until the student has agreed (FR-18.2)."""


def start(db: Session, candidate_id: str, mode: str, *, consent: bool) -> M18Session | None:
    """Returns the stored session, or ``None`` for practice: no row, no collection, nothing to leak (spec 6.1)."""
    policy = modes.policy(mode)  # type: ignore[arg-type]
    if not policy.stores_signals:
        return None
    if policy.needs_consent and not consent:
        raise ConsentRequired
    row = M18Session(candidate_id=candidate_id, mode=mode, consented_at=utcnow() if policy.needs_consent else None)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def _may_keep(row: M18Session) -> bool:
    return modes.may_store(row.mode, consented=row.consented_at is not None)  # type: ignore[arg-type]


def add_events(db: Session, row: M18Session, events: list[dict]) -> int:
    if not _may_keep(row):
        return 0
    for e in events:
        db.add(M18Event(session_id=row.id, **e))
    db.commit()
    return len(events)


def add_signal(db: Session, row: M18Session, signal: IntegritySignal) -> tuple[IntegritySignal | None, bool]:
    """Idempotent per (session, turn, kind), or per (session, kind, time) when no turn is named, so a retried batch adds
    nothing. Returns (signal, created); ``(None, False)`` if the mode keeps nothing."""
    if not _may_keep(row):
        return None, False
    turn = str(signal.turn_id) if signal.turn_id else None
    q = select(M18Signal).where(M18Signal.session_id == row.id, M18Signal.kind == signal.kind,
                                M18Signal.turn_id == turn)
    if turn is None:
        q = q.where(M18Signal.at_ms == signal.at_ms)
    found = db.exec(q).first()
    if found:
        return _signal(found), False
    db.add(M18Signal(id=signal.id, session_id=row.id, turn_id=turn, kind=signal.kind, at_ms=signal.at_ms,
                     duration_ms=signal.duration_ms, severity=signal.severity, confidence=signal.confidence,
                     evidence=[e.model_dump(mode="json") for e in signal.evidence], quality_gated=signal.quality_gated,
                     action_taken=signal.action_taken, resolution=signal.resolution))
    if signal.action_taken == "re_probe_scheduled":
        row.reprobes_issued += 1
        db.add(row)
    db.commit()
    _escalate(db, row)
    return signal, True


def _escalate(db: Session, row: M18Session) -> None:
    """Ask for a human to read the evidence when two independent kinds reach medium (escalation.py). Never a verdict."""
    rows = db.exec(select(M18Signal).where(M18Signal.session_id == row.id)).all()
    ids = {s.id for s in escalating([_signal(r) for r in rows])}
    for r in rows:
        if r.id in ids and r.action_taken != "human_review":
            r.action_taken = "human_review"
            db.add(r)
    db.commit()


def _signal(r: M18Signal) -> IntegritySignal:
    return IntegritySignal(id=r.id, session_id=r.session_id, turn_id=r.turn_id, kind=r.kind, at_ms=r.at_ms,  # type: ignore[arg-type]
                           duration_ms=r.duration_ms, severity=r.severity, confidence=r.confidence,  # type: ignore[arg-type]
                           evidence=r.evidence, quality_gated=r.quality_gated, action_taken=r.action_taken,  # type: ignore[arg-type]
                           resolution=r.resolution)  # type: ignore[arg-type]


def view(db: Session, row: M18Session, *, disclose: bool) -> SessionIntegrity:
    """The student's view of their own record. ``disclose`` stamps the first time they read it (FR-18.16)."""
    if disclose and row.disclosed_to_student_at is None:
        row.disclosed_to_student_at = utcnow()
        db.add(row)
        db.commit()
        db.refresh(row)
    signals = [_signal(r) for r in db.exec(select(M18Signal).where(M18Signal.session_id == row.id)
                                           .order_by(M18Signal.at_ms)).all()]
    return SessionIntegrity(session_id=row.id, mode=row.mode, signals=signals, band=band_for(signals),  # type: ignore[arg-type]
                            reprobes_issued=row.reprobes_issued, reprobes_passed=row.reprobes_passed,
                            disclosed_to_student_at=row.disclosed_to_student_at)


def erase(db: Session, row: M18Session) -> None:
    """Deletion on request (FR-18.20): signals, events and the session itself."""
    db.exec(delete(M18Event).where(M18Event.session_id == row.id))
    db.exec(delete(M18Signal).where(M18Signal.session_id == row.id))
    db.delete(row)
    db.commit()


def get(db: Session, session_id: uuid.UUID) -> M18Session | None:
    return db.get(M18Session, session_id)


__all__ = ["ConsentRequired", "add_events", "add_signal", "erase", "get", "start", "view"]
