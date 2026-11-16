"""Response-latency anomaly against the student's own baseline (FR-18.7, EC-18.7, EC-18.8)."""
from uuid import uuid4

import pytest
from ai_core import service
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from backend_M18_Integrity import db
from backend_M18_Integrity import latency as lat
from backend_M18_Integrity.app import app
from backend_M18_Integrity.tables import M18Latency

SERVICE = {"X-Service-Secret": service.secret()}
STUDENT = lambda c: {"X-Role": "student", "X-Candidate-Id": c}  # noqa: E731


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def new_session(client, cand, mode="self_assessed"):
    body = {"candidate_id": cand, "mode": mode, "consent": mode == "proctored"}
    return client.post("/v1/integrity/sessions", json=body, headers=STUDENT(cand)).json().get("session_id")


def answer(client, sid, ttft, difficulty="medium"):
    return client.post("/v1/integrity/answers", headers=SERVICE, json={
        "session_id": sid, "turn_id": str(uuid4()), "at_ms": 60_000, "ttft_ms": ttft, "difficulty": difficulty})


def history(client, cand, times=(10_000, 12_000, 11_000), sessions=3, difficulty="medium"):
    """`sessions` earlier sessions, each with the given start-delays."""
    for _ in range(sessions):
        sid = new_session(client, cand)
        for t in times:
            answer(client, sid, t, difficulty)


# ---- the rules -------------------------------------------------------------------------------------------------------
def test_no_baseline_without_three_sessions_and_three_answers():
    assert lat.baseline_from([10_000] * 5, sessions=2) is None
    assert lat.baseline_from([10_000, 11_000], sessions=3) is None
    assert lat.baseline_from([10_000, 11_000, 12_000], sessions=3) is not None


def test_a_very_regular_student_does_not_make_small_delays_look_huge():
    b = lat.baseline_from([10_000, 10_000, 10_000], sessions=3)
    assert b.sd_ms >= 2_500                                            # floored at a quarter of the mean
    assert lat.latency_signal(uuid4(), None, 0, 14_000, "medium", b) is None


def test_only_slower_than_their_own_usual_is_ever_a_signal():
    b = lat.baseline_from([10_000, 12_000, 11_000], sessions=3)
    fast = lat.latency_signal(uuid4(), None, 1000, 500, "medium", b)
    slow = lat.latency_signal(uuid4(), None, 60_000, 50_000, "medium", b)
    assert fast is None and slow is not None
    assert slow.severity == "low" and slow.action_taken == "noted" and slow.evidence


def test_a_start_delay_outside_the_plausible_range_is_ignored():
    b = lat.baseline_from([10_000, 12_000, 11_000], sessions=3)
    assert lat.latency_signal(uuid4(), None, 0, lat.MAX_TTFT_MS + 1, "medium", b) is None


# ---- through the service ---------------------------------------------------------------------------------------------
def test_ec_18_8_first_session_has_no_baseline_and_no_signal(client):
    sid = new_session(client, "first-timer")
    r = answer(client, sid, 90_000)
    assert r.status_code == 200 and r.json()["stored"] is True and r.json()["signal"] is None


def test_ec_18_7_a_fast_student_answering_fast_is_not_flagged(client):
    history(client, "fast-fiona", times=(2_000, 2_500, 3_000))
    r = answer(client, new_session(client, "fast-fiona"), 2_800)
    assert r.json()["signal"] is None


def test_a_much_later_start_than_their_own_usual_is_a_low_noted_signal_with_their_numbers(client):
    history(client, "steady-sam")
    sid = new_session(client, "steady-sam")
    r = answer(client, sid, 70_000).json()
    sig = r["signal"]
    assert sig["kind"] == "latency_anomaly" and sig["severity"] == "low" and sig["action_taken"] == "noted"
    desc = sig["evidence"][0]["description"]
    assert "70 seconds" in desc and "about 11 seconds" in desc and "9 earlier answers in 3 sessions" in desc
    assert "cheat" not in desc.lower() and "suspicious" not in desc.lower()


def test_difficulty_is_conditioned_on(client):
    history(client, "mixed-mia", difficulty="easy")               # lots of history, but only for easy questions
    r = answer(client, new_session(client, "mixed-mia"), 70_000, difficulty="hard")
    assert r.json()["signal"] is None                              # no hard-question baseline


@pytest.mark.gate
def test_a_latency_signal_alone_never_asks_for_a_person_and_never_moves_a_band_to_review(client):
    history(client, "alone-al")
    sid = new_session(client, "alone-al")
    answer(client, sid, 70_000)
    rec = client.get(f"/v1/integrity/{sid}", headers=STUDENT("alone-al")).json()
    assert [s["kind"] for s in rec["signals"]] == ["latency_anomaly"]
    assert rec["signals"][0]["action_taken"] == "noted"
    assert rec["band"] in ("clean", "minor_anomalies")


def test_a_retried_answer_adds_nothing(client):
    history(client, "retry-ray")
    sid = new_session(client, "retry-ray")
    body = {"session_id": sid, "turn_id": str(uuid4()), "at_ms": 60_000, "ttft_ms": 70_000, "difficulty": "medium"}
    first = client.post("/v1/integrity/answers", headers=SERVICE, json=body)
    again = client.post("/v1/integrity/answers", headers=SERVICE, json=body)
    assert first.json()["signal"] and again.json()["signal"] is None
    rec = client.get(f"/v1/integrity/{sid}", headers=STUDENT("retry-ray")).json()
    assert len(rec["signals"]) == 1


@pytest.mark.gate
def test_practice_keeps_no_start_delays_at_all(client):
    sid = new_session(client, "practice-pat", mode="practice")        # the route hands out an id, but no row exists
    r = client.post("/v1/integrity/answers", headers=SERVICE, json={
        "session_id": sid, "turn_id": str(uuid4()), "at_ms": 1, "ttft_ms": 5000, "difficulty": "easy"})
    assert r.status_code == 202 and r.json()["stored"] is False
    with Session(db.engine) as d:
        assert not d.exec(select(M18Latency).where(M18Latency.candidate_id == "practice-pat")).all()


@pytest.mark.gate
def test_only_the_service_can_send_start_delays(client):
    body = {"session_id": str(uuid4()), "turn_id": str(uuid4()), "at_ms": 1, "ttft_ms": 5000, "difficulty": "easy"}
    assert client.post("/v1/integrity/answers", json=body).status_code in (401, 403)
    assert client.post("/v1/integrity/answers", json=body, headers=STUDENT("x")).status_code in (401, 403)


@pytest.mark.gate
def test_deleting_a_session_takes_its_delays_out_of_the_baseline(client):
    cand = "erase-eve"
    history(client, cand, sessions=3)
    with Session(db.engine) as d:
        before = len(d.exec(select(M18Latency).where(M18Latency.candidate_id == cand)).all())
    sid = new_session(client, cand)
    answer(client, sid, 9_000)
    assert client.delete(f"/v1/integrity/{sid}", headers=STUDENT(cand)).status_code == 204
    with Session(db.engine) as d:
        assert len(d.exec(select(M18Latency).where(M18Latency.candidate_id == cand)).all()) == before
