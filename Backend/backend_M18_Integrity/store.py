"""Reads and writes M18's rows. Every write path asks ``modes`` first; nothing here scores anything (FR-18.14)."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta

from ai_core.timeutil import utcnow
from sqlalchemy import literal_column
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, delete, select, update

from . import appeals as rules
from . import attestation, config, latency, modes, probe, telemetry
from .bands import band_for
from .escalation import escalating
from .models import IntegritySignal, SessionIntegrity
from .tables import (
    M18Appeal,
    M18Coverage,
    M18Event,
    M18InterviewLink,
    M18Latency,
    M18ReprobeOutcome,
    M18Session,
    M18Signal,
)

#: How many flagged sessions the reviewer's page lists at once.
MAX_TO_READ = 100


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


def record_latency(db: Session, row: M18Session, *, turn_id: uuid.UUID, at_ms: int, ttft_ms: int,
                   difficulty: str) -> tuple[IntegritySignal | None, bool]:
    """Keep how long this answer took to start, and flag it only against this student's own earlier sessions.
    Returns (signal, created). Nothing is kept when the mode keeps nothing; a retried answer adds nothing."""
    if not _may_keep(row):
        return None, False
    turn = str(turn_id)
    mine = db.exec(select(M18Latency).where(M18Latency.session_id == row.id, M18Latency.turn_id == turn)).first()
    if mine:
        return None, False
    earlier = db.exec(select(M18Latency).where(M18Latency.candidate_id == row.candidate_id,
                                               M18Latency.session_id != row.id)).all()
    base = latency.baseline_from([e.ttft_ms for e in earlier if e.difficulty == difficulty],
                                 len({e.session_id for e in earlier}))
    db.add(M18Latency(session_id=row.id, candidate_id=row.candidate_id, turn_id=turn, difficulty=difficulty,
                      ttft_ms=ttft_ms))
    db.commit()
    signal = latency.latency_signal(row.id, turn_id, at_ms, ttft_ms, difficulty, base)
    if signal is None:
        return None, False
    return add_signal(db, row, signal)


def link_interview(db: Session, row: M18Session, interview_id: uuid.UUID) -> None:
    db.add(M18InterviewLink(session_id=row.id, interview_id=interview_id))
    db.commit()


def matches_interview(db: Session, row: M18Session, candidate_id: str | None, interview_id: uuid.UUID | None) -> bool:
    link = db.get(M18InterviewLink, row.id)
    if link is None:
        return candidate_id is None and interview_id is None
    return candidate_id == row.candidate_id and interview_id == link.interview_id


def declare_coverage(db: Session, row: M18Session, collectors: list[str]) -> None:
    """Record which collectors the client says it is running. Kept only where the mode keeps anything."""
    if not _may_keep(row):
        return
    have = {c.collector for c in db.exec(select(M18Coverage).where(M18Coverage.session_id == row.id)).all()}
    for name in dict.fromkeys(collectors):
        if name in attestation.COLLECTORS and name not in have:
            db.add(M18Coverage(session_id=row.id, collector=name))
    db.commit()


def attest(db: Session, row: M18Session):
    """What we can and cannot say about this session (spec 6.10). Built fresh each time from what is stored."""
    covered = db.exec(select(M18Coverage).where(M18Coverage.session_id == row.id)).all()
    monitored = frozenset(c.collector for c in covered)
    focus_events = db.exec(
        select(M18Event).where(M18Event.session_id == row.id, M18Event.kind.in_(("blur", "focus")))
    ).all()
    # A request can be retried after it was stored. An absence has one start time in the session.
    blur_starts = {event.at_ms for event in focus_events if event.kind == "blur"}
    measured = dict(telemetry.blur_durations([
        {"kind": event.kind, "at_ms": event.at_ms, "duration_ms": event.duration_ms}
        for event in focus_events
    ]))
    signals = tuple(_signal(r) for r in db.exec(select(M18Signal).where(M18Signal.session_id == row.id)).all())
    facts = attestation.Facts(row.id, monitored, tuple(measured.values()), len(blur_starts - measured.keys()),
                              row.reprobes_issued,
                              row.reprobes_passed, signals)
    return attestation.build(facts, utcnow())


def _escalate(db: Session, row: M18Session) -> None:
    """Ask for a human to read the evidence when two independent kinds reach medium (escalation.py). Never a verdict.
    Proctored only: a self-check is the student's alone, so it must never say that a person will read it."""
    if not modes.policy(row.mode).visible_to_institution:  # type: ignore[arg-type]
        return
    rows = db.exec(select(M18Signal).where(M18Signal.session_id == row.id)).all()
    ids = {s.id for s in escalating([_signal(r) for r in rows])}
    for r in rows:
        if r.id in ids and r.action_taken != "human_review":
            r.action_taken = "human_review"
            db.add(r)
        elif r.id not in ids and r.action_taken == "human_review":
            r.action_taken = "noted"            # what justified the review has since been dismissed or cleared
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


def sessions_of(db: Session, candidate_id: str, *, include_private: bool) -> list[tuple[M18Session, SessionIntegrity]]:
    """This student's stored sessions, newest first. Listing is not disclosure: nothing is stamped."""
    query = select(M18Session).where(M18Session.candidate_id == candidate_id)
    if not include_private:
        query = query.where(M18Session.mode == "proctored")
    order = [M18Session.created_at.desc()]  # type: ignore[attr-defined]
    if db.get_bind().dialect.name == "sqlite":
        # Several inserts can share one clock tick. UUIDs do not encode insertion order.
        order.append(literal_column("rowid").desc())
    rows = db.exec(query.order_by(*order)).all()
    return [(row, view(db, row, disclose=False)) for row in rows]


class ReprobeConflict(Exception):
    pass


def record_interview_reprobe(db: Session, row: M18Session, signal_id: uuid.UUID, *, answered_well: bool) -> bool | None:
    """Record the first outcome. A same-outcome retry returns the same result."""
    signal = db.get(M18Signal, signal_id)
    if not _may_keep(row) or signal is None or signal.session_id != row.id:
        return None
    previous = db.get(M18ReprobeOutcome, signal_id)
    if previous is None:
        if (signal.kind not in ("probe_collapse", "external_paste", "near_duplicate")
                or signal.quality_gated or signal.resolution != "open"
                or signal.action_taken not in ("re_probe_scheduled", "human_review")):
            raise ReprobeConflict("This flag has no open follow-up.")
        db.add(M18ReprobeOutcome(signal_id=signal_id, session_id=row.id, answered_well=answered_well))
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            previous = db.get(M18ReprobeOutcome, signal_id)
            if previous is None:
                raise
        else:
            resolved, knowledge_gap = probe.resolve_reprobe(_signal(signal), answered_well=answered_well)
            signal.resolution = resolved.resolution
            signal.severity = resolved.severity
            if answered_well:
                signal.action_taken = "noted"
                db.exec(update(M18Session).where(M18Session.id == row.id)
                        .values(reprobes_passed=M18Session.reprobes_passed + 1))
            db.add(signal)
            _escalate(db, row)
            return knowledge_gap
    if previous.answered_well != answered_well:
        raise ReprobeConflict("A different outcome was already recorded for this follow-up.")
    return not previous.answered_well


def erase(db: Session, row: M18Session) -> None:
    """Deletion on request (FR-18.20): signals, events and the session itself."""
    db.exec(delete(M18Appeal).where(M18Appeal.session_id == row.id))
    db.exec(delete(M18Event).where(M18Event.session_id == row.id))
    db.exec(delete(M18Latency).where(M18Latency.session_id == row.id))
    db.exec(delete(M18Coverage).where(M18Coverage.session_id == row.id))
    db.exec(delete(M18InterviewLink).where(M18InterviewLink.session_id == row.id))
    db.exec(delete(M18ReprobeOutcome).where(M18ReprobeOutcome.session_id == row.id))
    db.exec(delete(M18Signal).where(M18Signal.session_id == row.id))
    db.delete(row)
    db.commit()


def erase_candidate(db: Session, candidate_id: str) -> int:
    """Every session of one student. Returns how many went; safe to ask again if it stopped part way."""
    rows = db.exec(select(M18Session).where(M18Session.candidate_id == candidate_id)).all()
    for row in rows:
        erase(db, row)
    return len(rows)


def purge_expired(db: Session, *, now: datetime | None = None, days: int | None = None) -> dict:
    """Retention (FR-18.20): erase sessions older than the retention period, signals, events and all.

    A session with an appeal still waiting is kept until the appeal is decided: the student has a right to an outcome,
    and expiring the record would silently end it. Returns how many were erased and how many were held back."""
    keep = config.RETENTION_DAYS if days is None else days
    cutoff = (now or utcnow()) - timedelta(days=keep)
    old = db.exec(select(M18Session).where(M18Session.created_at < cutoff)).all()
    erased = held = 0
    for row in old:
        if db.exec(select(M18Appeal).where(M18Appeal.session_id == row.id, M18Appeal.status == "pending")).first():
            held += 1
            continue
        erase(db, row)
        erased += 1
    return {"erased": erased, "held_for_appeal": held, "retention_days": keep}


def record_reprobe(db: Session, row: M18Session, signal_id: uuid.UUID,
                   explained: bool) -> tuple[str, IntegritySignal | None]:
    """M06 reports how a re-probe went (spec 6.8). Explained well clears the flag, so it stops counting toward the
    band and toward escalation; not explained leaves it open, and only a person decides what that means (FR-18.14).
    Returns (what happened, the signal)."""
    sig = db.get(M18Signal, signal_id)
    if sig is None or sig.session_id != row.id:
        return "unknown_signal", None
    if not _may_keep(row):
        return "not_kept", None
    if sig.resolution not in (None, "open"):
        return "already_resolved", _signal(sig)
    if explained:
        sig.resolution = "cleared_by_reprobe"
        row.reprobes_passed += 1
        db.add(row)
        db.add(sig)
        db.commit()
        _escalate(db, row)
        db.refresh(sig)
        return "cleared", _signal(sig)
    return "left_open", _signal(sig)


class AppealRefused(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


def file_appeal(db: Session, signal_id: uuid.UUID, statement: str) -> M18Appeal:
    sig = db.get(M18Signal, signal_id)
    if sig is None:
        raise AppealRefused(404, "No flag with that id.")
    row = db.get(M18Session, sig.session_id)
    if row is None or row.mode != "proctored":
        # Self-assessed flags are seen by the student alone, so there is no one to appeal to.
        raise AppealRefused(409, "Appeals are for proctored sessions. A self-assessed flag is only ever seen by you.")
    if db.exec(select(M18Appeal).where(M18Appeal.signal_id == signal_id)).first():
        raise AppealRefused(409, "This flag has already been appealed; you can read the outcome on your record.")
    appeal = M18Appeal(signal_id=signal_id, session_id=row.id, candidate_id=row.candidate_id,
                       statement=statement.strip())
    sig.resolution = "appealed"
    db.add(appeal)
    db.add(sig)
    db.commit()
    db.refresh(appeal)
    _escalate(db, row)
    return appeal


def resolve_appeal(db: Session, appeal_id: uuid.UUID, outcome: str, note: str, reviewer_id: str) -> M18Appeal:
    appeal = db.get(M18Appeal, appeal_id)
    if appeal is None:
        raise AppealRefused(404, "No appeal with that id.")
    if appeal.status != "pending":
        raise AppealRefused(409, "This appeal has already been decided.")
    if not rules.explains(outcome, note):
        raise AppealRefused(422, f"Give the student a specific reason: at least {rules.MIN_NOTE_CHARS} characters.")
    sig = db.get(M18Signal, appeal.signal_id)
    appeal.status, appeal.reviewer_id, appeal.reviewer_note = outcome, reviewer_id, note.strip()
    appeal.resolved_at = utcnow()
    sig.resolution = rules.SIGNAL_RESOLUTION[outcome]
    if sig.resolution == "dismissed":
        sig.action_taken = "none"                          # nothing is done about a flag that was wrong
    db.add(appeal)
    db.add(sig)
    db.commit()
    row = db.get(M18Session, appeal.session_id)
    _escalate(db, row)
    db.refresh(appeal)
    return appeal


def flagged_for_a_person(db: Session) -> list[M18Session]:
    """Proctored sessions with a flag marked for a person to read, newest first."""
    ids = select(M18Signal.session_id).where(M18Signal.action_taken == "human_review")
    return list(db.exec(select(M18Session).where(M18Session.mode == "proctored", M18Session.id.in_(ids))  # type: ignore[attr-defined]
                        .order_by(M18Session.created_at.desc()).limit(MAX_TO_READ)).all())  # type: ignore[attr-defined]


def pending_appeals(db: Session) -> list[M18Appeal]:
    return list(db.exec(select(M18Appeal).where(M18Appeal.status == "pending").order_by(M18Appeal.submitted_at)).all())


def appeals_of_session(db: Session, session_id: uuid.UUID) -> list[M18Appeal]:
    return list(db.exec(select(M18Appeal).where(M18Appeal.session_id == session_id)
                        .order_by(M18Appeal.submitted_at)).all())


def signal_of(db: Session, signal_id: uuid.UUID) -> IntegritySignal | None:
    r = db.get(M18Signal, signal_id)
    return _signal(r) if r else None


def get(db: Session, session_id: uuid.UUID) -> M18Session | None:
    return db.get(M18Session, session_id)


__all__ = ["AppealRefused", "ConsentRequired", "add_events", "add_signal", "erase", "get", "start", "view"]
