"""M18 routes. Every route sits behind ``enforce_access`` on the ROUTER (access.py). The noun is ``integrity``.

    POST   /v1/integrity/sessions                  open a session (candidate in the body; practice keeps nothing)
    POST   /v1/integrity/{session_id}/telemetry    batched client events, mode-gated
    GET    /v1/integrity/{session_id}              the student's own record, with every flag and its evidence
    DELETE /v1/integrity/{session_id}              deletion request (FR-18.20)
    POST   /v1/integrity/probe-ladders             a closed probe ladder, from M06 (service secret only)
    POST   /v1/integrity/pastes                    a paste in the code editor, from M07 (service secret only)
"""
from __future__ import annotations

import uuid
from typing import Annotated, Literal

from ai_core.guard import require_candidate
from ai_core.identity import Principal
from ai_core.service import require_service
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlmodel import Session

from . import db, paste, probe, store
from . import telemetry as telemetry_mod
from .access import enforce_access
from .models import Mode, SessionIntegrity
from .modes import policy

router = APIRouter(prefix="/v1/integrity", tags=["integrity"], dependencies=[Depends(enforce_access)])
SessionDep = Annotated[Session, Depends(db.get_session)]
PrincipalDep = Annotated[Principal | None, Depends(enforce_access)]

MAX_BATCH = 500


class SessionIn(BaseModel):
    candidate_id: str
    mode: Mode
    consent: bool = Field(default=False, description="the student agreed on the consent screen (proctored only)")


class Event(BaseModel):
    kind: Literal["blur", "focus", "paste"]
    at_ms: int = Field(ge=0)
    duration_ms: int | None = Field(default=None, ge=0)
    detail: dict[str, int | str | bool] = Field(default_factory=dict, max_length=8)


class TelemetryIn(BaseModel):
    events: list[Event] = Field(max_length=MAX_BATCH)


class QuoteIn(BaseModel):
    turn_id: uuid.UUID
    text: str = Field(min_length=1, max_length=2000)
    t_start_ms: int = Field(ge=0)
    t_end_ms: int = Field(ge=0)


class ProbeLadderIn(BaseModel):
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
    p = policy(body.mode)
    return {"session_id": str(row.id) if row else str(uuid.uuid4()), "mode": body.mode,
            # The client instantiates its collectors only when this is true: in practice there is nothing to leak.
            "collecting": p.collects_telemetry, "recording_indicator": body.mode == "proctored",
            "visible_to_institution": p.visible_to_institution}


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


@router.delete("/{session_id}", status_code=204)
def delete_session(session_id: uuid.UUID, session: SessionDep) -> Response:
    store.erase(session, _mine(session, session_id))
    return Response(status_code=204)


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


@router.post("/probe-ladders", dependencies=[Depends(require_service)], status_code=201)
def probe_ladder(body: ProbeLadderIn, session: SessionDep, response: Response) -> dict:
    row = store.get(session, body.session_id)
    if row is None:
        # A practice session has no row by design. Say so, so M06 need not know the mode.
        response.status_code = 202
        return {"stored": False, "reason": "No data is kept for this session."}
    ladder = probe.ProbeLadderState(
        session_id=body.session_id, concept=body.concept, depth_0_score=body.depth_0_score,
        depth_2_score=body.depth_2_score, depth_0=probe.Quote(**body.depth_0.model_dump()),
        depth_2=probe.Quote(**body.depth_2.model_dump()), at_turn=body.at_turn)
    signal = probe.detect_probe_collapse(ladder)
    if signal is None:
        response.status_code = 200
        return {"stored": False, "signal": None}
    saved, created = store.add_signal(session, row, signal)
    response.status_code = 201 if created else 200
    return {"stored": created, "signal": saved.model_dump(mode="json") if saved else None,
            "reprobe_at_turn": probe.reprobe_turn(body.at_turn, 0.5) if created else None}
