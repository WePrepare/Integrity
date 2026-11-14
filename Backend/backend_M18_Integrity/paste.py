"""Paste classification (spec 6.5, FR-18.6): scaffold, internal or external.

Only ``external`` becomes a signal, and the action is a re-probe on the pasted region ("walk me through it"), which is
both the check and a good interview question. The pasted text is read here and never stored: the evidence says how much
was pasted and where, not what, so M18 keeps no copy of a student's code.
"""
from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Literal
from uuid import UUID, uuid4

from .models import IntegrityEvidence, IntegritySignal

MIN_CHARS = 40          # spec 6.5: below this, ignore
PASTE_CONFIDENCE = 0.6

PasteClass = Literal["ignore", "scaffold", "internal", "external"]


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def classify_paste(text: str, *, scaffold: Sequence[str] = (), earlier: str = "") -> PasteClass:
    """``scaffold``: the starter code or signature the student was given. ``earlier``: everything typed or pasted so
    far in this session. A paste of the student's own earlier code is ``internal`` (EC-18.6)."""
    if len(text) < MIN_CHARS:
        return "ignore"
    needle = _norm(text)
    if any(needle in _norm(s) for s in scaffold):
        return "scaffold"
    if needle in _norm(earlier):
        return "internal"
    return "external"


def paste_signal(session_id: UUID, at_ms: int, text: str, *, scaffold: Sequence[str] = (), earlier: str = "",
                 turn_id: UUID | None = None) -> tuple[PasteClass, IntegritySignal | None]:
    kind = classify_paste(text, scaffold=scaffold, earlier=earlier)
    if kind != "external":
        return kind, None
    lines = len(text.splitlines()) or 1
    return kind, IntegritySignal(
        id=uuid4(), session_id=session_id, turn_id=turn_id, kind="external_paste", at_ms=at_ms,
        severity="medium", confidence=PASTE_CONFIDENCE,
        evidence=[IntegrityEvidence(
            kind="code_diff", t_start_ms=at_ms, t_end_ms=at_ms,
            description=f"You pasted {len(text)} characters ({lines} line{'s' if lines != 1 else ''}) "
                        "that were not in your editor before.")],
        action_taken="re_probe_scheduled", resolution="open")
