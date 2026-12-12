"""The attestation (spec 6.10, EC-18.9, EC-18.15): what can be said, and what cannot, from what was watched."""
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from ai_core import service
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from backend_M18_Integrity import attestation as att
from backend_M18_Integrity import db, store
from backend_M18_Integrity.app import app
from backend_M18_Integrity.models import IntegrityEvidence, IntegritySignal
from backend_M18_Integrity.tables import M18Coverage

RIYA, ASHA = "riya-0001", "asha-0002"
SERVICE = {"X-Service-Secret": service.secret()}
CODE = "def lookup(table, key):\n    return table.get(key)\n\nprint(lookup({1: 2}, 1))\n"


def student(cid):
    return {"X-Role": "student", "X-Candidate-Id": cid}


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def open_session(client, mode="proctored", collectors=None, cid=RIYA):
    body = {"candidate_id": cid, "mode": mode, "consent": mode == "proctored", "collectors": collectors or []}
    r = client.post("/v1/integrity/sessions", json=body, headers=student(cid))
    assert r.status_code == 201, r.text
    return r.json()["session_id"]


def attest(client, sid, cid=RIYA):
    return client.get(f"/v1/integrity/{sid}/attestation", headers=student(cid))


# ---- the rules, pure -------------------------------------------------------------------------------------------------
def facts(**kw):
    base = dict(session_id=uuid4(), monitored=frozenset(), blur_lengths_ms=(), blurs_of_unknown_length=0,
                reprobes_issued=0, reprobes_passed=0, signals=())
    return att.Facts(**{**base, **kw})


def signal(kind="external_paste", resolution=None, gated=False):
    return IntegritySignal(id=uuid4(), session_id=uuid4(), kind=kind, at_ms=0, severity="medium", confidence=0.6,  # type: ignore[arg-type]
                           evidence=[IntegrityEvidence(kind="event_log", t_start_ms=0, t_end_ms=1, description="x")],
                           resolution=resolution, quality_gated=gated)  # type: ignore[arg-type]


NOW = datetime(2026, 11, 18, tzinfo=UTC)


def test_nothing_monitored_asserts_almost_nothing_and_says_what_it_could_not_watch():
    a = att.build(facts(), NOW)
    assert a.can_assert == ["Nothing recorded in this session changed any interview score"]
    assert any("window focus was not monitored" in c for c in a.cannot_assert)
    assert any("pasting was not monitored" in c for c in a.cannot_assert)
    for always in att.ALWAYS_CANNOT:
        assert always in a.cannot_assert
    assert a.band == "clean"


def test_a_watched_session_with_nothing_recorded_asserts_the_absences_it_actually_watched_for():
    a = att.build(facts(monitored=frozenset({"focus", "paste_editor"})), NOW)
    assert "The window was not recorded leaving the front" in a.can_assert
    assert "No external content was pasted into the editor" in a.can_assert
    assert not any("not monitored" in c for c in a.cannot_assert)


@pytest.mark.gate
def test_no_absence_is_asserted_for_something_that_was_not_watched():
    a = att.build(facts(monitored=frozenset({"focus"})), NOW)                    # focus only: pasting was not watched
    assert "No external content was pasted into the editor" not in a.can_assert
    assert any("pasting was not monitored" in c for c in a.cannot_assert)
    b = att.build(facts(monitored=frozenset({"paste_editor"})), NOW)
    assert not any("not recorded leaving" in c for c in b.can_assert)


@pytest.mark.gate
def test_camera_and_speaker_checks_are_never_asserted_even_if_a_client_says_it_ran_them():
    a = att.build(facts(monitored=frozenset(att.COLLECTORS)), NOW)
    text = " ".join(a.can_assert).lower()
    assert "speaker" not in text and "camera" not in text and "same person" not in text
    assert any("no speaker check is available" in c for c in a.cannot_assert)
    assert any("no camera check is available" in c for c in a.cannot_assert)


def test_blurs_are_counted_with_the_longest_and_unknown_lengths_are_counted_too():
    a = att.build(facts(monitored=frozenset({"focus"}), blur_lengths_ms=(4000, 31_000), blurs_of_unknown_length=1), NOW)
    assert "The window left the front 3 times, the longest 31 seconds" in a.can_assert
    one = att.build(facts(monitored=frozenset({"focus"}), blur_lengths_ms=(5000,)), NOW)
    assert "The window left the front 1 time, the longest 5 seconds" in one.can_assert


def test_pastes_are_stated_as_a_fact_and_a_dismissed_one_no_longer_counts():
    two = att.build(facts(monitored=frozenset({"paste_editor"}), signals=(signal(), signal())), NOW)
    assert "2 pastes of content that was not in the editor before were recorded" in two.can_assert
    cleared = att.build(facts(monitored=frozenset({"paste_editor"}), signals=(signal(resolution="dismissed"),)), NOW)
    assert "No external content was pasted into the editor" in cleared.can_assert
    assert "1 flag was reviewed by a person and dismissed" in cleared.can_assert


def test_follow_ups_are_reported_with_how_many_were_explained():
    a = att.build(facts(reprobes_issued=3, reprobes_passed=2), NOW)
    assert "A follow-up question was asked on 3 answers, and 2 were explained" in a.can_assert


def test_ec_18_9_signals_set_aside_for_poor_conditions_are_listed_as_a_limit():
    a = att.build(facts(signals=(signal("multi_face", gated=True),)), NOW)
    assert any("1 signal was set aside because conditions were too poor" in c for c in a.cannot_assert)


@pytest.mark.gate
def test_the_wording_is_evidence_not_accusation_and_carries_no_score():
    a = att.build(facts(monitored=frozenset(att.COLLECTORS), signals=(signal(), signal("focus_loss")),
                        reprobes_issued=2, reprobes_passed=1, blur_lengths_ms=(40_000,)), NOW)
    blob = " ".join(a.can_assert + a.cannot_assert).lower()
    for word in ("cheat", "fraud", "guilty", "dishonest", "suspicious", "impersonat", "violation", "fail", "score of"):
        assert word not in blob, word
    assert "Nothing recorded in this session changed any interview score" in a.can_assert


# ---- through the service ---------------------------------------------------------------------------------------------
def test_a_proctored_session_gets_an_attestation_built_from_what_was_declared(client):
    sid = open_session(client, collectors=["focus", "paste_editor"])
    got = attest(client, sid)
    assert got.status_code == 200
    a = got.json()
    assert "The window was not recorded leaving the front" in a["can_assert"]
    assert "No external content was pasted into the editor" in a["can_assert"]
    assert a["band"] == "clean" and a["issued_at"] and a["session_id"] == sid


def test_what_actually_happened_shows_up_in_it(client):
    sid = open_session(client, collectors=["focus", "paste_editor"])
    client.post(f"/v1/integrity/{sid}/telemetry", headers=student(RIYA),
                json={"events": [{"kind": "blur", "at_ms": 3000, "duration_ms": 30000}]})
    client.post("/v1/integrity/pastes", headers=SERVICE, json={"session_id": sid, "at_ms": 9000, "text": CODE})
    a = attest(client, sid).json()
    assert "The window left the front 1 time, the longest 30 seconds" in a["can_assert"]
    assert "1 paste of content that was not in the editor before was recorded" in a["can_assert"]
    assert "No external content was pasted into the editor" not in a["can_assert"]
    assert a["band"] in ("minor_anomalies", "review_recommended")


def test_a_session_that_declared_nothing_claims_nothing_beyond_the_always_list(client):
    sid = open_session(client)
    a = attest(client, sid).json()
    assert len(a["can_assert"]) == 1 and any("not monitored" in c for c in a["cannot_assert"])


def test_retried_focus_telemetry_counts_one_absence_in_the_attestation(client):
    sid = open_session(client, collectors=["focus"])
    batch = {"events": [{"kind": "blur", "at_ms": 1000}, {"kind": "focus", "at_ms": 9000}]}
    for _ in range(2):
        result = client.post(f"/v1/integrity/{sid}/telemetry", headers=student(RIYA), json=batch)
        assert result.status_code == 200
    assert "The window left the front 1 time, the longest 8 seconds" in attest(client, sid).json()["can_assert"]


@pytest.mark.gate
def test_only_proctored_sessions_get_one_and_unknown_ids_look_unknown(client):
    assert attest(client, open_session(client, "self_assessed")).status_code == 409
    assert attest(client, str(uuid4())).status_code == 404
    practice = open_session(client, "practice", collectors=["focus"])              # no row exists for practice
    assert attest(client, practice).status_code == 404


@pytest.mark.gate
def test_only_the_student_or_staff_who_may_see_the_record_can_read_it(client):
    sid = open_session(client)
    assert attest(client, sid, cid=ASHA).status_code == 403
    assert client.get(f"/v1/integrity/{sid}/attestation").status_code in (401, 403)


@pytest.mark.gate
def test_practice_stores_no_coverage_at_all(client):
    before = _coverage_count()
    open_session(client, "practice", collectors=["focus", "paste_editor"])
    assert _coverage_count() == before


@pytest.mark.gate
def test_ec_18_15_deleting_a_session_deletes_its_coverage_and_voids_the_attestation(client):
    sid = open_session(client, collectors=["focus", "paste_editor"])
    assert attest(client, sid).status_code == 200
    assert client.delete(f"/v1/integrity/{sid}", headers=student(RIYA)).status_code == 204
    with Session(db.engine) as d:
        assert not d.exec(select(M18Coverage).where(M18Coverage.session_id == UUID(sid))).all()
    assert attest(client, sid).status_code == 404


def test_declaring_the_same_collector_twice_is_stored_once(client):
    sid = open_session(client, collectors=["focus", "focus", "paste_editor"])
    with Session(db.engine) as d:
        row = store.get(d, UUID(sid))
        store.declare_coverage(d, row, ["focus"])
        rows = d.exec(select(M18Coverage).where(M18Coverage.session_id == UUID(sid))).all()
        names = sorted(c.collector for c in rows)
    assert names == ["focus", "paste_editor"]


def test_an_unknown_collector_name_is_refused(client):
    r = client.post("/v1/integrity/sessions", headers=student(RIYA),
                    json={"candidate_id": RIYA, "mode": "proctored", "consent": True, "collectors": ["microphone_spy"]})
    assert r.status_code == 422


def _coverage_count():
    with Session(db.engine) as d:
        return len(d.exec(select(M18Coverage)).all())
