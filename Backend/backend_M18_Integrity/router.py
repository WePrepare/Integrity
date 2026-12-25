"""M18 routes. Every route sits behind ``enforce_access`` on the ROUTER (access.py). The noun is ``integrity``.

    POST   /v1/integrity/sessions                  open a session (candidate in the body; practice keeps nothing)
    GET    /v1/integrity/candidates/{candidate_id}/sessions  the student's own past sessions
    POST   /v1/integrity/{session_id}/telemetry    batched client events, mode-gated
    GET    /v1/integrity/{session_id}              the student's own record, with every flag and its evidence
    GET    /v1/integrity/{session_id}/attestation  what can and cannot be said about a proctored session
    DELETE /v1/integrity/{session_id}              deletion request (FR-18.20)
    DELETE /v1/integrity/candidate/{candidate_id}  the same for every session of one student (Settings)
    POST   /v1/integrity/signals/{signal_id}/appeal  contest one flag (its student; proctored sessions only)
    GET    /v1/integrity/{session_id}/appeals      the student's appeals: outcome and the reviewer's note
    GET    /v1/integrity/appeals/queue             pending appeals, oldest first (admin)
    GET    /v1/integrity/reviews/queue             proctored sessions with a flag marked for a person to read (admin)
    POST   /v1/integrity/appeals/{appeal_id}/resolve  decide one, with a reason the student reads (admin)
    POST   /v1/integrity/probe-ladders             a closed probe ladder, from M06 (service secret only)
    POST   /v1/integrity/reprobe-outcomes          a completed follow-up (service secret only)
    POST   /v1/integrity/answers                   how long an answer took to start, from M06 (service secret only)
    POST   /v1/integrity/duplicates                an answer checked against known answers, from M06 (service only)
    POST   /v1/integrity/reprobes                  how a re-probe went, from M06 (service secret only)
    POST   /v1/integrity/retention/purge           erase what has outlived the retention period (service secret only)
    POST   /v1/integrity/pastes                    a paste in the code editor, from M07 (service secret only)
"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Literal

from ai_core.guard import require_candidate, require_role
from ai_core.identity import Principal, Role
from ai_core.service import require_service
from ai_core.timeutil import utcnow
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlmodel import Session

from . import appeals as rules
from . import config, db, latency, neardup, paste, probe, store
from . import telemetry as telemetry_mod
from .access import enforce_access
from .models import Mode, SessionIntegrity
from .modes import policy

router = APIRouter(prefix="/v1/integrity", tags=["integrity"], dependencies=[Depends(enforce_access)])
SessionDep = Annotated[Session, Depends(db.get_session)]
PrincipalDep = Annotated[Principal | None, Depends(enforce_access)]

MAX_BATCH = 500


class SessionIn(BaseModel):
    host_interview_id: uuid.UUID | None = None
    candidate_id: str
    mode: Mode
    consent: bool = Field(default=False, description="the student agreed on the consent screen (proctored only)")
    collectors: list[Literal["focus", "paste_editor", "face", "speaker"]] = Field(
        default_factory=list, max_length=8,
        description="what this client is actually watching; the attestation claims no more")


class Event(BaseModel):
    kind: Literal["blur", "focus", "paste"]
    at_ms: int = Field(ge=0)
    duration_ms: int | None = Field(default=None, ge=0)
    detail: dict[str, int | str | bool] = Field(default_factory=dict, max_length=8)


class TelemetryIn(BaseModel):
    events: list[Event] = Field(max_length=MAX_BATCH)


class QuoteIn(BaseModel):
    recorded_at: datetime | None = None
    turn_id: uuid.UUID
    text: str = Field(min_length=1, max_length=2000)
    t_start_ms: int = Field(ge=0)
    t_end_ms: int = Field(ge=0)


class ProbeLadderIn(BaseModel):
    candidate_id: str | None = None
    host_interview_id: uuid.UUID | None = None
    session_id: uuid.UUID
    concept: str
    depth_0_score: float = Field(ge=0, le=5)
    depth_2_score: float = Field(ge=0, le=5)
    depth_0: QuoteIn
    depth_2: QuoteIn
    at_turn: int = Field(ge=0)


def _mine(db_: Session, session_id: uuid.UUID):
    row = store.get(db_, session_id)
    if row is None:
        raise HTTPException(status_code=404, detail="No session with that id.")
    return row


@router.post("/sessions", status_code=201)
def open_session(body: SessionIn, session: SessionDep, principal: PrincipalDep) -> dict:
    require_candidate(principal, body.candidate_id)
    try:
        row = store.start(session, body.candidate_id, body.mode, consent=body.consent)
    except store.ConsentRequired:
        raise HTTPException(status_code=409, detail="A proctored session needs the student's consent first.") from None
    if row is not None and body.collectors:
        store.declare_coverage(session, row, body.collectors)
    if row is not None and body.host_interview_id is not None:
        store.link_interview(session, row, body.host_interview_id)
    p = policy(body.mode)
    return {"session_id": str(row.id) if row else str(uuid.uuid4()), "mode": body.mode,
            # The client instantiates its collectors only when this is true: in practice there is nothing to leak.
            "collecting": p.collects_telemetry, "recording_indicator": body.mode == "proctored",
            "kept_for_days": config.RETENTION_DAYS if p.stores_signals else 0,
            "visible_to_institution": p.visible_to_institution}


@router.get("/candidates/{candidate_id}/sessions")
def list_sessions(candidate_id: str, session: SessionDep, principal: PrincipalDep) -> list[dict]:
    """The router guard has already checked that the caller may see this student."""
    return [{"session_id": str(row.id), "mode": row.mode, "created_at": rules.aware(row.created_at).isoformat(),
             "band": view.band, "flags": len(view.signals)}
            for row, view in store.sessions_of(
                session, candidate_id, include_private=bool(principal and principal.is_self(candidate_id))
            )]


@router.post("/{session_id}/telemetry")
def telemetry(session_id: uuid.UUID, body: TelemetryIn, session: SessionDep) -> dict:
    row = _mine(session, session_id)
    events = [e.model_dump() for e in body.events]
    stored = store.add_events(session, row, events)
    made = 0
    for signal in telemetry_mod.focus_signals(row.id, events) if stored else []:
        _, created = store.add_signal(session, row, signal)
        made += created
    return {"stored": stored, "signals": made}


@router.get("/{session_id}", response_model=SessionIntegrity)
def get_session(session_id: uuid.UUID, session: SessionDep, principal: PrincipalDep) -> SessionIntegrity:
    row = _mine(session, session_id)
    return store.view(session, row, disclose=bool(principal and principal.is_self(row.candidate_id)))


@router.get("/{session_id}/attestation")
def get_attestation(session_id: uuid.UUID, session: SessionDep) -> dict:
    """What can and cannot be said about a proctored session (spec 6.10). Other modes produce none."""
    row = _mine(session, session_id)
    if not policy(row.mode).produces_attestation:  # type: ignore[arg-type]
        raise HTTPException(status_code=409, detail="No attestation is made for this kind of session.")
    return store.attest(session, row).model_dump(mode="json")


@router.delete("/{session_id}", status_code=204)
def delete_session(session_id: uuid.UUID, session: SessionDep) -> Response:
    store.erase(session, _mine(session, session_id))
    return Response(status_code=204)


@router.delete("/candidate/{candidate_id}", tags=["rights"])
def erase_candidate(candidate_id: str, session: SessionDep, principal: PrincipalDep) -> dict:
    """Settings, "Delete everything" (the platform's erase convention): every session, flag and appeal goes."""
    if principal is None or not (principal.is_self(candidate_id) or principal.role is Role.admin):
        raise HTTPException(status_code=403, detail="You can only erase your own data.")
    return {"erased": candidate_id, "removed": store.erase_candidate(session, candidate_id)}


class AppealIn(BaseModel):
    statement: str = Field(min_length=1, max_length=rules.MAX_STATEMENT_CHARS)


class ResolveIn(BaseModel):
    outcome: rules.AppealOutcome = Field(description="upheld: the student was right and the flag is dismissed")
    note: str = Field(max_length=rules.MAX_STATEMENT_CHARS, description="what the student reads, and why")


def _student_view(a) -> dict:
    """What the student sees. The reviewer's identity is not shown; their note is."""
    return {"id": str(a.id), "signal_id": str(a.signal_id), "statement": a.statement, "status": a.status,
            "reviewer_note": a.reviewer_note, "submitted_at": a.submitted_at.isoformat(),
            "due_by": rules.due_by(a.submitted_at).isoformat(),
            "resolved_at": a.resolved_at.isoformat() if a.resolved_at else None,
            "cost_of_appealing": "none"}


@router.post("/signals/{signal_id}/appeal", status_code=201)
def appeal(signal_id: uuid.UUID, body: AppealIn, session: SessionDep) -> dict:
    try:
        return _student_view(store.file_appeal(session, signal_id, body.statement))
    except store.AppealRefused as e:
        raise HTTPException(status_code=e.status, detail=e.message) from None


@router.get("/{session_id}/appeals")
def session_appeals(session_id: uuid.UUID, session: SessionDep) -> list[dict]:
    row = _mine(session, session_id)
    return [_student_view(a) for a in store.appeals_of_session(session, row.id)]


@router.get("/appeals/queue")
def appeal_queue(session: SessionDep, _: Annotated[Principal, Depends(require_role(Role.admin))]) -> list[dict]:
    """Oldest first. A reviewer sees the flag, its evidence and the student's statement together, so a flag is never
    read without knowing it was contested (spec 8)."""
    now = utcnow()
    out = []
    for a in store.pending_appeals(session):
        sig = store.signal_of(session, a.signal_id)
        row = store.get(session, a.session_id)
        view = store.view(session, row, disclose=False)
        out.append({"id": str(a.id), "statement": a.statement, "submitted_at": a.submitted_at.isoformat(),
                    "due_by": rules.due_by(a.submitted_at).isoformat(),
                    "overdue": rules.overdue(a.submitted_at, now),
                    "signal": sig.model_dump(mode="json") if sig else None, "session_band": view.band,
                    "other_signals": len(view.signals) - 1})
    return out


@router.get("/reviews/queue")
def review_queue(session: SessionDep, _: Annotated[Principal, Depends(require_role(Role.admin))]) -> list[dict]:
    """The sessions whose flags say "A person will read this", with the evidence that asked for it. There is nothing to
    decide here: a flag changes only when the student contests it. Until 2026-12-25 nobody could see this list."""
    out = []
    for row in store.flagged_for_a_person(session):
        view = store.view(session, row, disclose=False)
        out.append({"session_id": str(row.id), "created_at": rules.aware(row.created_at).isoformat(), "band": view.band,
                    "signals": [s.model_dump(mode="json") for s in view.signals if s.action_taken == "human_review"]})
    return out


@router.post("/appeals/{appeal_id}/resolve")
def resolve_appeal(appeal_id: uuid.UUID, body: ResolveIn, session: SessionDep,
                   reviewer: Annotated[Principal, Depends(require_role(Role.admin))]) -> dict:
    try:
        return _student_view(store.resolve_appeal(session, appeal_id, body.outcome, body.note, reviewer.subject))
    except store.AppealRefused as e:
        raise HTTPException(status_code=e.status, detail=e.message) from None


class PasteIn(BaseModel):
    session_id: uuid.UUID
    at_ms: int = Field(ge=0)
    text: str = Field(min_length=1, max_length=50_000, description="read to classify, never stored")
    scaffold: list[str] = Field(default_factory=list, max_length=50)
    earlier: str = Field(default="", max_length=200_000)
    turn_id: uuid.UUID | None = None


@router.post("/pastes", dependencies=[Depends(require_service)], status_code=201)
def classify_paste(body: PasteIn, session: SessionDep, response: Response) -> dict:
    """From the code editor (M07): a paste plus the starter code and what was typed. Only ``external`` is kept."""
    row = store.get(session, body.session_id)
    if row is None:
        response.status_code = 202
        return {"stored": False, "reason": "No data is kept for this session."}
    kind, signal = paste.paste_signal(body.session_id, body.at_ms, body.text, scaffold=body.scaffold,
                                      earlier=body.earlier, turn_id=body.turn_id)
    if signal is None:
        response.status_code = 200
        return {"stored": False, "class": kind}
    saved, created = store.add_signal(session, row, signal)
    response.status_code = 201 if created else 200
    return {"stored": created, "class": kind, "signal": saved.model_dump(mode="json") if saved else None,
            "probe": {"about": "the pasted code", "prompt": "Walk me through this part."} if created else None}


class AnswerIn(BaseModel):
    session_id: uuid.UUID
    turn_id: uuid.UUID
    at_ms: int = Field(ge=0)
    ttft_ms: int = Field(ge=0, le=latency.MAX_TTFT_MS)
    difficulty: str = Field(min_length=1, max_length=32)


@router.post("/answers", dependencies=[Depends(require_service)], status_code=201)
def answer_started(body: AnswerIn, session: SessionDep, response: Response) -> dict:
    """A start-delay is kept for the student's own baseline. Flagged only when slower than their usual."""
    row = store.get(session, body.session_id)
    if row is None:
        response.status_code = 202
        return {"stored": False, "reason": "No data is kept for this session."}
    signal, created = store.record_latency(session, row, turn_id=body.turn_id, at_ms=body.at_ms,
                                           ttft_ms=body.ttft_ms, difficulty=body.difficulty)
    response.status_code = 201 if created else 200
    return {"stored": True, "signal": signal.model_dump(mode="json") if signal and created else None}


class ReferenceIn(BaseModel):
    id: str = Field(min_length=1, max_length=100)
    label: str = Field(min_length=1, max_length=200, description="what the student is told it matched")
    text: str = Field(min_length=1, max_length=neardup.MAX_TEXT_CHARS)


class DuplicateIn(BaseModel):
    session_id: uuid.UUID
    turn_id: uuid.UUID
    at_ms: int = Field(ge=0)
    text: str = Field(min_length=1, max_length=neardup.MAX_TEXT_CHARS, description="read to compare, never stored")
    references: list[ReferenceIn] = Field(max_length=neardup.MAX_REFERENCES, description="never stored")


@router.post("/duplicates", dependencies=[Depends(require_service)], status_code=201)
def check_duplicate(body: DuplicateIn, session: SessionDep, response: Response) -> dict:
    """Only the fact of a match is kept (which reference, how much), never the answer or the reference text."""
    row = store.get(session, body.session_id)
    if row is None:
        response.status_code = 202
        return {"stored": False, "reason": "No data is kept for this session."}
    match, signal = neardup.duplicate_signal(
        body.session_id, body.turn_id, body.at_ms, body.text,
        [neardup.Reference(r.id, r.label, r.text) for r in body.references])
    if signal is None or match is None:
        response.status_code = 200
        return {"stored": False, "match": None}
    saved, created = store.add_signal(session, row, signal)
    response.status_code = 201 if created else 200
    return {"stored": created,
            "match": {"reference_id": match.reference.id, "containment": round(match.containment, 2)},
            "signal": saved.model_dump(mode="json") if saved else None,
            "probe": {"about": "this answer", "prompt": "Walk me through how you got to this."} if created else None}


@router.post("/probe-ladders", dependencies=[Depends(require_service)], status_code=201)
def probe_ladder(body: ProbeLadderIn, session: SessionDep, response: Response) -> dict:
    row = store.get(session, body.session_id)
    if row is None:
        # A practice session has no row by design. Say so, so M06 need not know the mode.
        response.status_code = 202
        return {"stored": False, "reason": "No data is kept for this session."}
    if not store.matches_interview(session, row, body.candidate_id, body.host_interview_id):
        raise HTTPException(status_code=404, detail="No Integrity session for this interview.")
    if body.host_interview_id is not None and any(
        quote.recorded_at is None or rules.aware(quote.recorded_at) < rules.aware(row.created_at)
        for quote in (body.depth_0, body.depth_2)
    ):
        response.status_code = 202
        return {"stored": False, "reason": "The ladder predates Integrity collection."}
    ladder = probe.ProbeLadderState(
        session_id=body.session_id, concept=body.concept, depth_0_score=body.depth_0_score,
        depth_2_score=body.depth_2_score, depth_0=probe.Quote(**body.depth_0.model_dump(exclude={"recorded_at"})),
        depth_2=probe.Quote(**body.depth_2.model_dump(exclude={"recorded_at"})), at_turn=body.at_turn)
    signal = probe.detect_probe_collapse(ladder)
    if signal is None:
        response.status_code = 200
        return {"stored": False, "signal": None}
    saved, created = store.add_signal(session, row, signal)
    response.status_code = 201 if created else 200
    return {"stored": created, "signal": saved.model_dump(mode="json") if saved else None,
            "reprobe_at_turn": probe.reprobe_turn(body.at_turn, 0.5) if saved and saved.resolution == "open" else None}


class ReprobeIn(BaseModel):
    session_id: uuid.UUID
    signal_id: uuid.UUID
    explained: bool = Field(description="the student walked through it well: whether, never how well")


@router.post("/reprobes", dependencies=[Depends(require_service)])
def reprobe_outcome(body: ReprobeIn, session: SessionDep, response: Response) -> dict:
    """An explained re-probe closes the flag rather than leaving a permanent mark (spec 2.3). Not explained changes
    nothing by itself: the flag stays open for a person to read."""
    row = store.get(session, body.session_id)
    if row is None:
        response.status_code = 202
        return {"result": "not_kept", "reason": "No data is kept for this session."}
    result, signal = store.record_reprobe(session, row, body.signal_id, body.explained)
    if result == "unknown_signal":
        raise HTTPException(status_code=404, detail="No flag with that id in this session.")
    return {"result": result, "signal": signal.model_dump(mode="json") if signal else None}


@router.post("/retention/purge", dependencies=[Depends(require_service)])
def purge(session: SessionDep) -> dict:
    """For a scheduler. Sessions past the retention period are erased; one with an appeal still pending is held."""
    return store.purge_expired(session)



class ReprobeOutcomeIn(BaseModel):
    candidate_id: str | None = None
    host_interview_id: uuid.UUID | None = None
    session_id: uuid.UUID
    signal_id: uuid.UUID
    answered_well: bool


@router.post("/reprobe-outcomes", dependencies=[Depends(require_service)])
def interview_reprobe_outcome(body: ReprobeOutcomeIn, session: SessionDep) -> dict:
    row = store.get(session, body.session_id)
    if row is None or not store.matches_interview(session, row, body.candidate_id, body.host_interview_id):
        raise HTTPException(status_code=404, detail="No follow-up for this session.")
    try:
        gap = store.record_interview_reprobe(session, row, body.signal_id, answered_well=body.answered_well)
    except store.ReprobeConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if gap is None:
        raise HTTPException(status_code=404, detail="No follow-up for this session.")
    return {"cleared": not gap, "knowledge_gap": gap}
