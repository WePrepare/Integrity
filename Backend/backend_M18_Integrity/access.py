"""Who is asking, declared once on the ROUTER so no route can be written without it.

A session id in the path is resolved to its student, so knowing an id is never enough.
Unknown ids resolve to ``None``: the guard lets them through and the handler 404s,
so a stranger cannot learn which ids exist.
"""
from __future__ import annotations

import uuid

from ai_core.guard import candidate_guard
from ai_core.identity import Principal
from fastapi import Depends, Request
from sqlmodel import Session

from .db import get_session
from .tables import M18Session


def session_owner(db: Session, session_id: str) -> str | None:
    try:
        row = db.get(M18Session, uuid.UUID(str(session_id)))
    except ValueError:
        return None
    return row.candidate_id if row else None


def enforce_access(request: Request, db: Session = Depends(get_session)) -> Principal | None:
    return candidate_guard({"session_id": lambda s: session_owner(db, s)})(request)


__all__ = ["enforce_access", "session_owner"]
