"""Tables and routes: mode gating on the wire, disclosure, deletion, and refusing strangers."""
import uuid

import pytest
from ai_core import service
from ai_core.testing import assert_refuses_strangers
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from backend_M18_Integrity import db
from backend_M18_Integrity.app import app
from backend_M18_Integrity.tables import M18Event, M18ReprobeOutcome, M18Session, M18Signal

RIYA, ASHA = "riya-0001", "asha-0002"


def student(cid):
    return {"X-Role": "student", "X-Candidate-Id": cid}


SERVICE = {"X-Service-Secret": service.secret()}


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def open_(client, mode, cid=RIYA, consent=False):
    return client.post("/v1/integrity/sessions", json={"candidate_id": cid, "mode": mode, "consent": consent},
                       headers=student(cid))


def ladder(sid, d0=4.5, d2=0.5):
    def q(t0):
        return {"turn_id": str(uuid.uuid4()), "text": "a hash map hashes the key",
                "t_start_ms": t0, "t_end_ms": t0 + 3000}

    return {"session_id": sid, "concept": "hash maps", "depth_0_score": d0, "depth_2_score": d2,
            "depth_0": q(1000), "depth_2": q(40000), "at_turn": 5}


def count(model):
    with Session(db.engine) as s:
        return len(s.exec(select(model)).all())


@pytest.mark.gate
def test_practice_opens_nothing_and_stores_nothing(client):
    before = (count(M18Session), count(M18Event), count(M18Signal))
    got = open_(client, "practice").json()
    assert got["collecting"] is False and got["visible_to_institution"] is False
    # A client that sends anyway gets 404 and nothing lands.
    sid = got["session_id"]
    assert client.post(f"/v1/integrity/{sid}/telemetry", headers=student(RIYA),
                       json={"events": [{"kind": "blur", "at_ms": 1}]}).status_code == 404
    assert client.post("/v1/integrity/probe-ladders", headers=SERVICE, json=ladder(sid)).status_code == 202
    assert (count(M18Session), count(M18Event), count(M18Signal)) == before


def test_proctored_needs_consent_and_shows_the_recording_indicator(client):
    assert open_(client, "proctored").status_code == 409
    got = open_(client, "proctored", consent=True).json()
    assert got["recording_indicator"] is True and got["collecting"] is True and got["visible_to_institution"] is True


def test_self_assessed_collects_but_is_not_visible_to_the_institution(client):
    got = open_(client, "self_assessed").json()
    assert got["collecting"] is True and got["visible_to_institution"] is False and got["recording_indicator"] is False


def test_a_student_cannot_open_a_session_for_someone_else(client):
    body = {"candidate_id": ASHA, "mode": "self_assessed"}
    r = client.post("/v1/integrity/sessions", json=body, headers=student(RIYA))
    assert r.status_code == 403


def test_telemetry_is_stored_validated_and_capped(client):
    sid = open_(client, "self_assessed").json()["session_id"]
    ev = {"kind": "blur", "at_ms": 5000, "duration_ms": 4000}
    url = f"/v1/integrity/{sid}/telemetry"
    # Two identical blurs: both events are kept, but they are one moment, so one signal.
    assert client.post(url, headers=student(RIYA), json={"events": [ev, ev]}).json() == {"stored": 2, "signals": 1}
    bad = client.post(url, headers=student(RIYA), json={"events": [{"kind": "mood", "at_ms": 1}]})
    assert bad.status_code == 422                                    # no inference: unknown kinds are refused
    huge = client.post(url, headers=student(RIYA), json={"events": [ev] * 501})
    assert huge.status_code == 422


def test_probe_ladder_stores_a_signal_with_evidence_once_and_the_student_sees_it_all(client):
    sid = open_(client, "self_assessed").json()["session_id"]
    body = ladder(sid)
    first = client.post("/v1/integrity/probe-ladders", headers=SERVICE, json=body)
    assert first.status_code == 201 and 2 <= first.json()["reprobe_at_turn"] - 5 <= 4
    again = client.post("/v1/integrity/probe-ladders", headers=SERVICE, json=body)
    assert again.status_code == 200 and again.json()["stored"] is False       # idempotent per turn and kind
    got = client.get(f"/v1/integrity/{sid}", headers=student(RIYA)).json()
    assert len(got["signals"]) == 1 and got["band"] == "minor_anomalies"
    sig = got["signals"][0]
    assert sig["kind"] == "probe_collapse" and len(sig["evidence"]) == 2 and sig["action_taken"] == "re_probe_scheduled"
    assert got["reprobes_issued"] == 1 and "score" not in str(got.keys()).lower()


def test_honest_decline_stores_nothing(client):
    sid = open_(client, "self_assessed").json()["session_id"]
    r = client.post("/v1/integrity/probe-ladders", headers=SERVICE, json=ladder(sid, d0=4.0, d2=3.0))
    assert r.status_code == 200 and r.json() == {"stored": False, "signal": None}


def test_probe_ladders_need_the_service_secret(client):
    sid = open_(client, "self_assessed").json()["session_id"]
    assert client.post("/v1/integrity/probe-ladders", json=ladder(sid), headers=student(RIYA)).status_code in (401, 403)


def test_host_ladder_requires_correct_interview_and_post_consent_answers(client):
    host = str(uuid.uuid4())
    opened = client.post("/v1/integrity/sessions", headers=student(RIYA), json={
        "candidate_id": RIYA, "mode": "proctored", "consent": True, "host_interview_id": host,
    })
    sid = opened.json()["session_id"]
    body = {**ladder(sid), "candidate_id": RIYA, "host_interview_id": host}
    url = "/v1/integrity/probe-ladders"
    assert client.post(url, headers=SERVICE, json={**body, "host_interview_id": str(uuid.uuid4())}).status_code == 404
    body["depth_0"]["recorded_at"] = "2000-01-01T00:00:00Z"
    body["depth_2"]["recorded_at"] = "2000-01-01T00:01:00Z"
    assert client.post(url, headers=SERVICE, json=body).status_code == 202
    assert client.get(f"/v1/integrity/{sid}", headers=student(RIYA)).json()["signals"] == []


@pytest.mark.parametrize("answered_well", [True, False])
def test_service_records_a_followup_once_and_deletion_erases_it(client, answered_well):
    sid = open_(client, "proctored", consent=True).json()["session_id"]
    other = open_(client, "proctored", consent=True).json()["session_id"]
    flag = client.post("/v1/integrity/probe-ladders", json=ladder(sid), headers=SERVICE).json()["signal"]
    url = "/v1/integrity/reprobe-outcomes"
    body = {"session_id": sid, "signal_id": flag["id"], "answered_well": answered_well}
    assert client.post(url, json=body, headers=student(RIYA)).status_code in (401, 403)
    assert client.post(url, json={**body, "session_id": other}, headers=SERVICE).status_code == 404
    for _ in range(2):
        result = client.post(url, json=body, headers=SERVICE)
        assert result.status_code == 200
        assert result.json() == {"cleared": answered_well, "knowledge_gap": not answered_well}
    assert client.post(url, json={**body, "answered_well": not answered_well}, headers=SERVICE).status_code == 409

    report = client.get(f"/v1/integrity/{sid}", headers=student(RIYA)).json()
    assert report["reprobes_issued"] == 1
    assert report["reprobes_passed"] == int(answered_well)
    assert report["signals"][0]["resolution"] == ("cleared_by_reprobe" if answered_well else "open")
    assert report["band"] == ("clean" if answered_well else "minor_anomalies")
    assert client.delete(f"/v1/integrity/{sid}", headers=student(RIYA)).status_code == 204
    with Session(db.engine) as data:
        assert data.get(M18ReprobeOutcome, uuid.UUID(flag["id"])) is None


@pytest.mark.gate
def test_disclosure_is_stamped_when_the_student_first_reads_their_own_record(client):
    sid = open_(client, "proctored", consent=True).json()["session_id"]
    admin = {"X-Role": "admin", "X-Candidate-Id": "admin-1"}
    assert client.get(f"/v1/integrity/{sid}", headers=admin).json()["disclosed_to_student_at"] is None
    first = client.get(f"/v1/integrity/{sid}", headers=student(RIYA)).json()["disclosed_to_student_at"]
    assert first is not None
    assert client.get(f"/v1/integrity/{sid}", headers=student(RIYA)).json()["disclosed_to_student_at"] == first


@pytest.mark.gate
def test_self_assessed_sessions_are_private_even_from_an_admin(client):
    private = open_(client, "self_assessed").json()["session_id"]
    shared = open_(client, "proctored", consent=True).json()["session_id"]
    admin = {"X-Role": "admin", "X-Candidate-Id": "admin-1"}
    assert client.get(f"/v1/integrity/{private}", headers=admin).status_code == 403
    url = f"/v1/integrity/candidates/{RIYA}/sessions"
    admin_ids = {row["session_id"] for row in client.get(url, headers=admin).json()}
    student_ids = {row["session_id"] for row in client.get(url, headers=student(RIYA)).json()}
    assert shared in admin_ids and private not in admin_ids
    assert private in student_ids


@pytest.mark.gate
def test_a_student_cannot_read_or_delete_anothers_session(client):
    sid = open_(client, "self_assessed").json()["session_id"]
    assert client.get(f"/v1/integrity/{sid}", headers=student(ASHA)).status_code == 403
    assert client.delete(f"/v1/integrity/{sid}", headers=student(ASHA)).status_code == 403
    unknown = client.get(f"/v1/integrity/{uuid.uuid4()}", headers=student(ASHA))
    assert unknown.status_code == 404                                  # unknown ids look unknown


@pytest.mark.gate
def test_deletion_removes_session_signals_and_events(client):
    sid = open_(client, "self_assessed").json()["session_id"]
    paste = {"events": [{"kind": "paste", "at_ms": 9}]}
    client.post(f"/v1/integrity/{sid}/telemetry", headers=student(RIYA), json=paste)
    client.post("/v1/integrity/probe-ladders", headers=SERVICE, json=ladder(sid))
    assert client.delete(f"/v1/integrity/{sid}", headers=student(RIYA)).status_code == 204
    with Session(db.engine) as s:
        u = uuid.UUID(sid)
        assert s.get(M18Session, u) is None
        assert not s.exec(select(M18Signal).where(M18Signal.session_id == u)).all()
        assert not s.exec(select(M18Event).where(M18Event.session_id == u)).all()
    assert client.get(f"/v1/integrity/{sid}", headers=student(RIYA)).status_code == 404


@pytest.mark.gate
def test_every_session_route_refuses_strangers(client):
    """ai_core's shared check only walks ``{candidate_id}`` paths, and ours name a session. So walk them here: every
    route with ``{session_id}`` in its path must refuse a stranger who knows a real id, and nobody at all."""
    sid = open_(client, "self_assessed").json()["session_id"]
    calls = {"GET": client.get, "DELETE": client.delete,
             "POST": lambda url, headers: client.post(url, headers=headers, json={"events": []})}
    checked = []
    for path, methods in app.openapi()["paths"].items():
        if "{session_id}" not in path:
            continue
        for method in methods:
            call = calls[method.upper()]
            url = path.replace("{session_id}", sid)
            assert call(url, headers=student(ASHA)).status_code == 403, (method, path)
            assert call(url, headers={}).status_code in (401, 403), (method, path)
            checked.append((method.upper(), path))
    assert {"GET", "DELETE", "POST"} <= {m for m, _ in checked}
    assert client.get(f"/v1/integrity/{sid}", headers=student(RIYA)).status_code == 200   # the owner still gets in


@pytest.mark.gate
def test_no_candidate_route_serves_a_stranger(client):
    assert ("GET", "/v1/integrity/candidates/{candidate_id}/sessions") in assert_refuses_strangers(client, app)


def test_every_route_is_under_the_integrity_noun_or_is_meta():
    # `/v1/deps` is the one path every module serves (the System page asks each for it).
    own = {p for p in app.openapi()["paths"] if p.startswith("/v1/") and p != "/v1/deps"}
    assert own and all(p.startswith("/v1/integrity/") for p in own)
