"""The appeal rules (spec 6.9, FR-18.17, EC-18.11, EC-18.12). Pure: no database, no clock of its own.

Words are used the way AC-18.10 uses them: an appeal is **upheld** when the student was right, and a flag is then
**dismissed**. An appeal is **dismissed** when the flag stands, and the flag is then **upheld**. A high share of upheld
appeals means the thresholds are wrong, which is why the share is tracked.

An appeal never costs the student anything: it changes no band except by dismissing a flag, adds no signal, and the
reviewer must explain a rejection specifically (EC-18.12).
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Literal

AppealOutcome = Literal["upheld", "dismissed"]

#: What the flag becomes for each outcome of the appeal.
SIGNAL_RESOLUTION: dict[str, str] = {"upheld": "dismissed", "dismissed": "upheld"}

#: Spec 6.9: human review within two working days. Saturday and Sunday are skipped; holidays are not known here.
REVIEW_WORKING_DAYS = 2

MIN_NOTE_CHARS = 20          # a rejection has to say something specific; a bare "no" is not an explanation
MAX_STATEMENT_CHARS = 2000


def aware(dt: datetime) -> datetime:
    """SQLite hands back naive datetimes; every one stored here is UTC."""
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def add_working_days(start: datetime, days: int) -> datetime:
    d = start
    while days > 0:
        d += timedelta(days=1)
        if d.weekday() < 5:
            days -= 1
    return d


def due_by(submitted_at: datetime) -> datetime:
    return add_working_days(aware(submitted_at), REVIEW_WORKING_DAYS)


def overdue(submitted_at: datetime, now: datetime) -> bool:
    return aware(now) > due_by(submitted_at)


def explains(outcome: str, note: str) -> bool:
    """Both outcomes carry the reviewer's note to the student. Below the minimum it is not an explanation."""
    return outcome in SIGNAL_RESOLUTION and len(note.strip()) >= MIN_NOTE_CHARS
