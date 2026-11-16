"""Near-duplicate matching against known model answers (spec 6.3, FR-18.9, Trap 3). Pure.

This is a factual claim, not a guess: "most of this answer's wording is also in this published answer." It is the
honest replacement for an AI-text classifier, which this module never is (FR-18.19). The match is exact on word
shingles, so it is deterministic and explainable; a hashing sketch (MinHash) only becomes worth it when the reference
set outgrows what a caller sends with one request. Neither the answer nor the reference text is ever stored.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from uuid import UUID, uuid4

from .models import IntegrityEvidence, IntegritySignal

SHINGLE_WORDS = 5
#: Too short an answer shares phrases with anything ("it runs in O(n) time"); below this it says nothing. [chosen]
MIN_SHINGLES = 20
#: Share of THIS answer's phrases that also appear in one reference. [chosen]; tune on the false-positive suite.
MATCH_FROM = 0.8
NEARDUP_CONFIDENCE = 0.7
MAX_REFERENCES = 200
MAX_TEXT_CHARS = 20_000

_WORD = re.compile(r"[a-z0-9]+")


def shingles(text: str) -> set[tuple[str, ...]]:
    words = _WORD.findall(text.lower())
    return {tuple(words[i:i + SHINGLE_WORDS]) for i in range(len(words) - SHINGLE_WORDS + 1)}


@dataclass(frozen=True)
class Reference:
    id: str
    label: str            # what the student may be told, e.g. "the published answer for Two Sum"
    text: str


@dataclass(frozen=True)
class Match:
    reference: Reference
    containment: float    # share of the answer's phrases found in the reference
    jaccard: float


def best_match(answer: str, references: list[Reference]) -> Match | None:
    mine = shingles(answer)
    if len(mine) < MIN_SHINGLES:
        return None
    best: Match | None = None
    for ref in references:
        theirs = shingles(ref.text)
        if not theirs:
            continue
        shared = len(mine & theirs)
        m = Match(ref, shared / len(mine), shared / len(mine | theirs))
        if best is None or (m.containment, m.jaccard) > (best.containment, best.jaccard):
            best = m
    return best if best and best.containment >= MATCH_FROM else None


def duplicate_signal(session_id: UUID, turn_id: UUID, at_ms: int, answer: str,
                     references: list[Reference]) -> tuple[Match | None, IntegritySignal | None]:
    m = best_match(answer, references)
    if m is None:
        return None, None
    return m, IntegritySignal(
        id=uuid4(), session_id=session_id, turn_id=turn_id, kind="near_duplicate", at_ms=at_ms, severity="medium",
        confidence=NEARDUP_CONFIDENCE,
        evidence=[IntegrityEvidence(
            kind="transcript_span", t_start_ms=at_ms, t_end_ms=at_ms,
            description=(f"About {round(m.containment * 100)}% of the phrases in this answer also appear, in the same "
                         f"wording, in {m.reference.label}."))],
        action_taken="re_probe_scheduled", resolution="open")
