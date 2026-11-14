"""Graded bands, never a boolean (FR-18.13). A band describes signals for people to read; it feeds no score."""
from __future__ import annotations

from .models import Band, IntegritySignal

_WEIGHT = {"info": 0, "low": 1, "medium": 3, "high": 6}


def band_for(signals: list[IntegritySignal]) -> Band:
    """Quality-gated signals are suppressed (FR-18.18). Thresholds are [chosen]; tune on the false-positive suite."""
    points = sum(_WEIGHT[s.severity] * s.confidence for s in signals if not s.quality_gated)
    if points < 1:
        return "clean"
    if points < 4:
        return "minor_anomalies"
    if points < 9:
        return "review_recommended"
    return "strong_anomalies"
