"""Spec section 5. Deliberately absent: any field a scoring module reads (FR-18.14)."""
from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

Mode = Literal["practice", "self_assessed", "proctored"]
SignalKind = Literal["probe_collapse", "focus_loss", "external_paste", "latency_anomaly", "style_shift",
                     "near_duplicate", "speaker_mismatch", "multi_face", "reading_gaze", "face_absent"]
Band = Literal["clean", "minor_anomalies", "review_recommended", "strong_anomalies"]


class IntegrityEvidence(BaseModel):
    kind: Literal["event_log", "transcript_span", "audio_clip", "frame_hash", "keystroke_window", "code_diff"]
    t_start_ms: int
    t_end_ms: int
    description: str                      # student-readable
    artifact_uri: str | None = None


class IntegritySignal(BaseModel):
    id: UUID
    session_id: UUID
    turn_id: UUID | None = None
    kind: SignalKind
    at_ms: int
    duration_ms: int | None = None
    severity: Literal["info", "low", "medium", "high"]
    confidence: float = Field(ge=0, le=1)
    evidence: list[IntegrityEvidence]
    quality_gated: bool = False
    action_taken: Literal["none", "noted", "re_probe_scheduled", "human_review"] = "none"
    resolution: Literal["open", "cleared_by_reprobe", "upheld", "dismissed", "appealed"] | None = None

    @field_validator("evidence")
    @classmethod
    def _evidence_required(cls, v):
        if not v:
            raise ValueError("a signal without evidence is an accusation (spec 5)")
        return v


class Attestation(BaseModel):
    session_id: UUID
    can_assert: list[str]
    cannot_assert: list[str]              # the honest limits are the product (spec 15.4)
    band: Band
    issued_at: datetime


class SessionIntegrity(BaseModel):
    session_id: UUID
    mode: Mode
    signals: list[IntegritySignal] = []
    band: Band = "clean"
    reprobes_issued: int = 0
    reprobes_passed: int = 0
    disclosed_to_student_at: datetime | None = None
    attestation: Attestation | None = None
