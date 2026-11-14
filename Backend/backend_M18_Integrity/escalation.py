"""When a person should look (spec 6.3). Never a verdict: ``human_review`` means a reviewer is asked to read the
evidence, the student has already seen it and can appeal, and nothing about the student's score changes (FR-18.14).

    No single signal above ``low`` produces any action other than a re-probe. Escalation needs two independent signal
    kinds at ``medium`` or above in the same session, or one ``high`` with good audio quality.
"""
from __future__ import annotations

from .models import IntegritySignal

_RANK = {"info": 0, "low": 1, "medium": 2, "high": 3}


def _counts(s: IntegritySignal) -> bool:
    """Suppressed signals and signals a re-probe has cleared do not count toward escalation."""
    return not s.quality_gated and s.resolution not in ("cleared_by_reprobe", "dismissed")


def escalating(signals: list[IntegritySignal], *, audio_quality_good: bool = False) -> list[IntegritySignal]:
    """The signals that justify asking for human review, or an empty list."""
    live = [s for s in signals if _counts(s) and _RANK[s.severity] >= _RANK["medium"]]
    high = [s for s in live if s.severity == "high" and s.kind == "speaker_mismatch" and audio_quality_good]
    if high:
        return high
    kinds = {s.kind for s in live}
    return live if len(kinds) >= 2 else []
