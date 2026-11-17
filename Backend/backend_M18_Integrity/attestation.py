"""The attestation: what we can say about a proctored session, and, just as plainly, what we cannot (spec 6.10, 15.4).

"A proctoring claim without stated limits is marketing; one with them is evidence." So the two lists are built from what
was actually monitored in THIS session, never from what the product could do in general:

  - A thing is asserted only if its collector was active here AND the build can really check it. "No external content
    was pasted" is not said of a session where pasting was never watched; it moves to the other list with its reason.
  - Checks this version does not have at all (the speaker and camera checks) are always on the "cannot assert" list,
    even if a client says it ran them: nothing server side verified them.
  - Nothing here is a verdict. It states facts and limits, uses no accusing words, and carries no score (FR-18.14).

Pure: no database, no clock of its own.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from .bands import band_for
from .models import Attestation, IntegritySignal

#: What a client may say it was watching. Only the first two can ground an assertion in this build.
COLLECTORS = ("focus", "paste_editor", "face", "speaker")
CHECKABLE = frozenset({"focus", "paste_editor"})

#: Always true of any session, whatever was monitored (spec 6.10).
ALWAYS_CANNOT = (
    "Whether a second person was present off-camera",
    "Whether a second device was in use",
    "Whether the candidate had seen these specific questions before",
)

NOT_WATCHED = {
    "focus": "Whether the window stayed in front: window focus was not monitored in this session",
    "paste_editor": "Whether anything was pasted into the editor: pasting was not monitored in this session",
}
NOT_AVAILABLE = {
    "face": "Whether the candidate stayed in front of the camera: no camera check is available in this version",
    "speaker": "Whether the same person spoke throughout: no speaker check is available in this version",
}


@dataclass(frozen=True)
class Facts:
    """Everything the attestation is built from. Gathered by the store; nothing else is read."""
    session_id: UUID
    monitored: frozenset[str]            # collectors the client declared active
    blur_lengths_ms: tuple[int, ...]     # blurs whose length is known
    blurs_of_unknown_length: int
    reprobes_issued: int
    reprobes_passed: int
    signals: tuple[IntegritySignal, ...]


def _n(count: int, noun: str) -> str:
    return f"{count} {noun}{'' if count == 1 else 's'}"


def build(facts: Facts, issued_at: datetime) -> Attestation:
    can: list[str] = []
    cannot: list[str] = []
    live = [s for s in facts.signals if s.resolution != "dismissed"]

    if "focus" in facts.monitored:
        known = facts.blur_lengths_ms
        total = len(known) + facts.blurs_of_unknown_length
        if total == 0:
            can.append("The window was not recorded leaving the front")
        else:
            longest = f", the longest {round(max(known) / 1000)} seconds" if known else ""
            can.append(f"The window left the front {_n(total, 'time')}{longest}")
    else:
        cannot.append(NOT_WATCHED["focus"])

    if "paste_editor" in facts.monitored:
        pastes = sum(1 for s in live if s.kind == "external_paste")
        if pastes == 0:
            can.append("No external content was pasted into the editor")
        else:
            verb = "was" if pastes == 1 else "were"
            can.append(f"{_n(pastes, 'paste')} of content that was not in the editor before {verb} recorded")
    else:
        cannot.append(NOT_WATCHED["paste_editor"])

    if facts.reprobes_issued:
        can.append(f"A follow-up question was asked on {_n(facts.reprobes_issued, 'answer')}, and "
                   f"{facts.reprobes_passed} {'was' if facts.reprobes_passed == 1 else 'were'} explained")

    dismissed = sum(1 for s in facts.signals if s.resolution == "dismissed")
    if dismissed:
        can.append(f"{_n(dismissed, 'flag')} {'was' if dismissed == 1 else 'were'} reviewed by a person and dismissed")

    can.append("Nothing recorded in this session changed any interview score")

    cannot.extend(NOT_AVAILABLE.values())                       # never asserted, whatever the client says it ran
    cannot.extend(ALWAYS_CANNOT)

    gated = sum(1 for s in facts.signals if s.quality_gated)
    if gated:
        cannot.append(f"{_n(gated, 'signal')} {'was' if gated == 1 else 'were'} set aside because conditions were too "
                      "poor to read them reliably")

    return Attestation(session_id=facts.session_id, can_assert=can, cannot_assert=cannot,
                       band=band_for(list(facts.signals)), issued_at=issued_at)
