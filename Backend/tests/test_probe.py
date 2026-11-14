from uuid import uuid4

import pytest

from backend_M18_Integrity import bands, probe
from backend_M18_Integrity.probe import ProbeLadderState, Quote


def ladder(d0, d2, concept="hash maps"):
    sid = uuid4()
    return ProbeLadderState(sid, concept, d0, d2,
                            Quote(uuid4(), "A hash map gives O(1) average lookup via hashing", 1000, 9000),
                            Quote(uuid4(), "um, it just does", 40000, 43000), at_turn=5)


@pytest.mark.gate
def test_fluent_then_empty_fires_medium_never_higher():
    s = probe.detect_probe_collapse(ladder(4.5, 0.5))
    assert s and s.kind == "probe_collapse" and s.severity == "medium"
    assert s.action_taken == "re_probe_scheduled" and s.resolution == "open"


def test_confidence_is_capped_and_scales_with_the_gap():
    assert probe.detect_probe_collapse(ladder(5, 0)).confidence == 0.8
    assert probe.detect_probe_collapse(ladder(3.5, 1.0)).confidence == pytest.approx(0.625)


@pytest.mark.parametrize("d0,d2", [(3.4, 0.5), (4.5, 1.1), (3.0, 2.0), (2.0, 0.0), (4.0, 3.0)])
def test_gradual_or_weak_answers_do_not_fire(d0, d2):
    """An honest partially-knowledgeable student degrades gradually; a weak depth 0 is just a weak answer."""
    assert probe.detect_probe_collapse(ladder(d0, d2)) is None


def test_evidence_quotes_the_students_own_words_in_readable_form():
    s = probe.detect_probe_collapse(ladder(4.5, 0.5))
    assert len(s.evidence) == 2 and all(e.kind == "transcript_span" for e in s.evidence)
    assert "O(1) average lookup" in s.evidence[0].description and "it just does" in s.evidence[1].description
    assert (s.evidence[1].t_start_ms, s.evidence[1].t_end_ms) == (40000, 43000)


@pytest.mark.parametrize("pick,expected", [(0.0, 7), (0.34, 8), (0.99, 9)])
def test_reprobe_is_two_to_four_turns_later_never_immediate(pick, expected):
    assert probe.reprobe_turn(5, pick) == expected
    assert all(5 + 2 <= probe.reprobe_turn(5, p / 100) <= 5 + 4 for p in range(100))


def test_answering_the_reprobe_well_clears_the_signal():
    s = probe.detect_probe_collapse(ladder(4.5, 0.5))
    cleared, gap = probe.resolve_reprobe(s, answered_well=True)
    assert cleared.resolution == "cleared_by_reprobe" and cleared.severity == "info" and gap is False
    assert bands.band_for([cleared]) == "clean"          # info carries no weight
    assert s.severity == "medium"                         # the original is untouched


def test_answering_poorly_stands_and_is_also_recorded_as_a_knowledge_gap():
    s = probe.detect_probe_collapse(ladder(4.5, 0.5))
    stands, gap = probe.resolve_reprobe(s, answered_well=False)
    assert stands.resolution == "open" and stands.severity == "medium" and gap is True
