"""The host-facing half (re-probe outcomes, the client) and retention (FR-18.15, FR-18.20)."""
import uuid
from datetime import timedelta

import pytest
from ai_core import service
from ai_core.timeutil import utcnow
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from backend_M18_Integrity import config, db
from backend_M18_Integrity.app import app
from backend_M18_Integrity.client import IntegrityClient
from backend_M18_Integrity.tables import M18Appeal, M18Event, M18Latency, M18Session, M18Signal

RIYA = "riya-0101"
STUDENT = {"X-Role": "student", "X-Candidate-Id": RIYA}
ADMIN = {"X-Role": "admin", "X-Candidate-Id": "reviewer-1"}
SERVICE = {"X-Service-Secret": service.secret()}


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def open_(client, mode="self_assessed", consent=False):
    return client.post("/v1/integrity/sessions", headers=STUDENT,
                       json={"candidate_id": RIYA, "mode": mode, "consent": consent}).json()


def quote(t0):
    return {"turn_id": str(uuid.uuid4()), "text": "a hash map hashes the key", "t_start_ms": t0, "t_end_ms": t0 + 3000}


def collapse(client, sid, mode_headers=SERVICE):
    body = {"session_id": sid, "concept": "hash maps", "depth_0_score": 4.5, "depth_2_score": 0.5,
            "depth_0": quote(1000), "depth_2": quote(40000), "at_turn": 5}
    return client.post("/v1/integrity/probe-ladders", headers=mode_headers, json=body).json()["signal"]


def age(session_id, days):
    with Session(db.engine) as s:
        row = s.get(M18Session, uuid.UUID(session_id))
        row.created_at = utcnow() - timedelta(days=days)
        s.add(row)
        s.commit()


def exists(session_id):
    with Session(db.engine) as s:
        return s.get(M18Session, uuid.UUID(session_id)) is not None


def test_an_explained_reprobe_clears_the_flag_and_the_band(client):
    sid = open_(client)["session_id"]
    sig = collapse(client, sid)
    got = client.get(f"/v1/integrity/{sid}", headers=STUDENT).json()
    assert got["band"] == "minor_anomalies" and got["reprobes_passed"] == 0
    r = client.post("/v1/integrity/reprobes", headers=SERVICE,
                    json={"session_id": sid, "signal_id": sig["id"], "explained": True})
    assert r.status_code == 200 and r.json()["result"] == "cleared"
    got = client.get(f"/v1/integrity/{sid}", headers=STUDENT).json()
    assert got["band"] == "clean" and got["reprobes_passed"] == 1
    assert got["signals"][0]["resolution"] == "cleared_by_reprobe"      # still disclosed, with its evidence
    assert got["signals"][0]["evidence"]
    again = client.post("/v1/integrity/reprobes", headers=SERVICE,
                        json={"session_id": sid, "signal_id": sig["id"], "explained": True})
    assert again.json()["result"] == "already_resolved"
    assert client.get(f"/v1/integrity/{sid}", headers=STUDENT).json()["reprobes_passed"] == 1


def test_a_reprobe_that_did_not_land_changes_nothing_and_adds_no_penalty(client):
    sid = open_(client)["session_id"]
    sig = collapse(client, sid)
    r = client.post("/v1/integrity/reprobes", headers=SERVICE,
                    json={"session_id": sid, "signal_id": sig["id"], "explained": False})
    assert r.json()["result"] == "left_open"
    got = client.get(f"/v1/integrity/{sid}", headers=STUDENT).json()
    assert got["band"] == "minor_anomalies" and got["reprobes_passed"] == 0
    assert got["signals"][0]["severity"] == sig["severity"]              # nothing is raised by failing a re-probe


def test_reprobe_route_is_service_only_refuses_foreign_flags_and_ignores_practice(client):
    sid = open_(client)["session_id"]
    other = open_(client)["session_id"]
    sig = collapse(client, sid)
    body = {"session_id": other, "signal_id": sig["id"], "explained": True}
    assert client.post("/v1/integrity/reprobes", headers=STUDENT, json=body).status_code == 401
    assert client.post("/v1/integrity/reprobes", headers=SERVICE, json=body).status_code == 404
    practice = open_(client, "practice")["session_id"]
    r = client.post("/v1/integrity/reprobes", headers=SERVICE,
                    json={"session_id": practice, "signal_id": sig["id"], "explained": True})
    assert r.status_code == 202 and r.json()["result"] == "not_kept"


def test_a_cleared_reprobe_lifts_a_human_review_it_had_justified(client):
    sid = open_(client, "proctored", consent=True)["session_id"]
    sig = collapse(client, sid)                                           # medium, probe collapse
    client.post("/v1/integrity/pastes", headers=SERVICE, json={
        "session_id": sid, "at_ms": 9000, "text": "def f(x):\n    return sorted(set(x), key=len)\n" * 5})
    got = client.get(f"/v1/integrity/{sid}", headers=STUDENT).json()
    assert {s["action_taken"] for s in got["signals"]} >= {"human_review"}
    client.post("/v1/integrity/reprobes", headers=SERVICE,
                json={"session_id": sid, "signal_id": sig["id"], "explained": True})
    after = client.get(f"/v1/integrity/{sid}", headers=STUDENT).json()
    assert "human_review" not in {s["action_taken"] for s in after["signals"]}


def test_the_host_client_reaches_every_route_and_survives_an_unreachable_m18(client):
    host = IntegrityClient(client, secret=service.secret())
    sid = open_(client)["session_id"]
    ladder = host.probe_ladder(sid, concept="hash maps", depth_0_score=4.5, depth_2_score=0.5,
                               depth_0=quote(1000), depth_2=quote(40000), at_turn=5)
    assert ladder and ladder["stored"] is True
    turn = uuid.uuid4()
    assert host.answer_started(sid, turn, at_ms=1000, ttft_ms=900, difficulty="medium")["stored"] is True
    dup = host.duplicates(sid, uuid.uuid4(), at_ms=2000, text="an answer", references=[
        {"id": "r1", "label": "model answer", "text": "something else"}])
    assert dup is not None and dup["stored"] is False
    p = host.paste(sid, at_ms=3000, text="print('hello')\n" * 20)
    assert p and p["class"] == "external" and p["probe"]
    out = host.reprobe_outcome(sid, ladder["signal"]["id"], explained=True)
    assert out and out["result"] == "cleared"

    class Down:
        def post(self, *a, **k):
            raise ConnectionError("m18 is not running")

    assert IntegrityClient(Down(), secret="x").paste(sid, at_ms=1, text="x") is None
    assert IntegrityClient(client, secret="wrong").paste(sid, at_ms=1, text="x") is None   # 401 narrows, never raises


def test_retention_erases_what_is_older_than_the_period_and_keeps_the_rest(client):
    old, fresh = open_(client)["session_id"], open_(client)["session_id"]
    collapse(client, old)
    client.post(f"/v1/integrity/{old}/telemetry", headers=STUDENT,
                json={"events": [{"kind": "blur", "at_ms": 5000, "duration_ms": 4000}]})
    client.post("/v1/integrity/answers", headers=SERVICE, json={
        "session_id": old, "turn_id": str(uuid.uuid4()), "at_ms": 1, "ttft_ms": 800, "difficulty": "easy"})
    age(old, config.RETENTION_DAYS + 1)
    age(fresh, config.RETENTION_DAYS - 1)
    assert client.post("/v1/integrity/retention/purge", headers=STUDENT).status_code == 401
    r = client.post("/v1/integrity/retention/purge", headers=SERVICE).json()
    assert r["erased"] >= 1 and r["retention_days"] == config.RETENTION_DAYS
    assert not exists(old) and exists(fresh)
    with Session(db.engine) as s:                                          # nothing of it is left anywhere
        sid = uuid.UUID(old)
        for model in (M18Signal, M18Event, M18Latency):
            assert not s.exec(select(model).where(model.session_id == sid)).all()


def test_a_session_with_an_appeal_waiting_is_not_erased_until_it_is_decided(client):
    sid = open_(client, "proctored", consent=True)["session_id"]
    sig = collapse(client, sid)
    ap = client.post(f"/v1/integrity/signals/{sig['id']}/appeal", headers=STUDENT, json={"statement": "I had notes."})
    assert ap.status_code == 201
    age(sid, config.RETENTION_DAYS + 30)
    r = client.post("/v1/integrity/retention/purge", headers=SERVICE).json()
    assert r["held_for_appeal"] >= 1 and exists(sid)
    done = client.post(f"/v1/integrity/appeals/{ap.json()['id']}/resolve", headers=ADMIN, json={
        "outcome": "upheld", "note": "You walked through the mechanism clearly when asked, so this is dismissed."})
    assert done.status_code == 200
    client.post("/v1/integrity/retention/purge", headers=SERVICE)
    assert not exists(sid)
    with Session(db.engine) as s:
        assert not s.exec(select(M18Appeal).where(M18Appeal.session_id == uuid.UUID(sid))).all()


def test_the_student_is_told_how_long_a_record_is_kept(client):
    assert open_(client)["kept_for_days"] == config.RETENTION_DAYS
    assert open_(client, "practice")["kept_for_days"] == 0
