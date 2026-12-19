"""Graded bands, never a boolean (FR-18.13). A band describes signals for people to read; it feeds no score."""
from __future__ import annotations

from .models import Band, IntegritySignal

_WEIGHT = {"info": 0, "low": 1, "medium": 3, "high": 6}


def band_for(signals: list[IntegritySignal]) -> Band:
    """Suppressed (FR-18.18), dismissed and re-probe-cleared signals do not count. Thresholds are [chosen]; tune on
    the false-positive suite."""
    live = [s for s in signals if not s.quality_gated and s.resolution not in ("dismissed", "cleared_by_reprobe")]
    points = sum(_WEIGHT[s.severity] * s.confidence for s in live)
    if all(s.severity == "info" for s in live):
        return "clean"
    if points < 4:
        return "minor_anomalies"
    if points < 9:
        return "review_recommended"
    return "strong_anomalies"
