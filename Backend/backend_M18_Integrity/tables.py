"""M18's tables, all ``m18_``.

A practice session never gets a row here: nothing to store means nothing to leak (spec 6.1).
"""
from __future__ import annotations

import uuid
from datetime import datetime

from ai_core.timeutil import utcnow
from sqlalchemy import JSON, Column
from sqlmodel import Field, SQLModel


class M18Session(SQLModel, table=True):
    __tablename__ = "m18_session"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    candidate_id: str = Field(index=True)
    mode: str                                        # self_assessed | proctored (never practice)
    consented_at: datetime | None = None             # required before any proctored data is kept
    reprobes_issued: int = 0
    reprobes_passed: int = 0
    disclosed_to_student_at: datetime | None = None  # FR-18.16: set the first time the student reads their own record
    created_at: datetime = Field(default_factory=utcnow, index=True)


class M18Signal(SQLModel, table=True):
    __tablename__ = "m18_signal"

    id: uuid.UUID = Field(primary_key=True)
    session_id: uuid.UUID = Field(index=True, foreign_key="m18_session.id")
    turn_id: str | None = None
    kind: str
    at_ms: int
    duration_ms: int | None = None
    severity: str
    confidence: float
    evidence: list = Field(default_factory=list, sa_column=Column(JSON))   # never empty (models.py enforces it)
    quality_gated: bool = False
    action_taken: str = "none"
    resolution: str | None = None
    created_at: datetime = Field(default_factory=utcnow)


class M18InterviewLink(SQLModel, table=True):
    __tablename__ = "m18_interview_link"

    session_id: uuid.UUID = Field(primary_key=True, foreign_key="m18_session.id")
    interview_id: uuid.UUID


class M18ReprobeOutcome(SQLModel, table=True):
    """One recorded follow-up outcome per Integrity signal."""

    __tablename__ = "m18_reprobe_outcome"

    signal_id: uuid.UUID = Field(primary_key=True, foreign_key="m18_signal.id")
    session_id: uuid.UUID = Field(index=True, foreign_key="m18_session.id")
    answered_well: bool


class M18Event(SQLModel, table=True):
    """Raw client telemetry (blur, focus, paste). Kept only while the mode allows it; deleted with the session."""

    __tablename__ = "m18_event"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    session_id: uuid.UUID = Field(index=True, foreign_key="m18_session.id")
    kind: str
    at_ms: int
    duration_ms: int | None = None
    detail: dict = Field(default_factory=dict, sa_column=Column(JSON))
    created_at: datetime = Field(default_factory=utcnow)


class M18Appeal(SQLModel, table=True):
    """A student's contest of one flag (FR-18.17). Deciding it never deletes it: the student keeps the outcome."""

    __tablename__ = "m18_appeal"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    signal_id: uuid.UUID = Field(index=True, foreign_key="m18_signal.id")
    session_id: uuid.UUID = Field(index=True, foreign_key="m18_session.id")
    candidate_id: str = Field(index=True)
    statement: str
    status: str = "pending"                               # pending | upheld (student right) | dismissed (flag stands)
    reviewer_id: str | None = None
    reviewer_note: str | None = None
    submitted_at: datetime = Field(default_factory=utcnow, index=True)
    resolved_at: datetime | None = None


class M18Latency(SQLModel, table=True):
    """How long an answer took to start, kept only to be a student's own baseline later (FR-18.7). Practice keeps none.
    Deleted with its session, so deleting a session also takes it out of the baseline."""

    __tablename__ = "m18_latency"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    session_id: uuid.UUID = Field(index=True, foreign_key="m18_session.id")
    candidate_id: str = Field(index=True)
    turn_id: str
    difficulty: str
    ttft_ms: int
    created_at: datetime = Field(default_factory=utcnow)


class M18Coverage(SQLModel, table=True):
    """What the client said it was watching in a session, so the attestation never claims more than was covered."""

    __tablename__ = "m18_coverage"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    session_id: uuid.UUID = Field(index=True, foreign_key="m18_session.id")
    collector: str
    declared_at: datetime = Field(default_factory=utcnow)
