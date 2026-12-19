"""Who is asking, declared once on the ROUTER so no route can be written without it.

A session id in the path is resolved to its student, so knowing an id is never enough.
Unknown ids resolve to ``None``: the guard lets them through and the handler 404s,
so a stranger cannot learn which ids exist.
"""
from __future__ import annotations

import uuid

from ai_core.guard import candidate_guard
from ai_core.identity import Principal
from fastapi import Depends, HTTPException, Request
from sqlmodel import Session

from .db import get_session
from .tables import M18Appeal, M18Session, M18Signal


def session_owner(db: Session, session_id: str) -> str | None:
    try:
        row = db.get(M18Session, uuid.UUID(str(session_id)))
    except ValueError:
        return None
    return row.candidate_id if row else None


def signal_owner(db: Session, signal_id: str) -> str | None:
    try:
        sig = db.get(M18Signal, uuid.UUID(str(signal_id)))
    except ValueError:
        return None
    return session_owner(db, str(sig.session_id)) if sig else None


def appeal_owner(db: Session, appeal_id: str) -> str | None:
    try:
        row = db.get(M18Appeal, uuid.UUID(str(appeal_id)))
    except ValueError:
        return None
    return row.candidate_id if row else None


def enforce_access(request: Request, db: Session = Depends(get_session)) -> Principal | None:
    principal = candidate_guard({"session_id": lambda s: session_owner(db, s),
                                 "signal_id": lambda s: signal_owner(db, s),
                                 "appeal_id": lambda a: appeal_owner(db, a)})(request)
    session_id = request.path_params.get("session_id")
    if session_id is not None:
        try:
            row = db.get(M18Session, uuid.UUID(str(session_id)))
        except ValueError:
            return principal
        if row and row.mode == "self_assessed" and not (principal and principal.is_self(row.candidate_id)):
            raise HTTPException(status_code=403, detail="Self-assessed sessions are private to the student.")
    return principal


__all__ = ["appeal_owner", "enforce_access", "session_owner", "signal_owner"]
