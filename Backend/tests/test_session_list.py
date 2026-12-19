"""A student finds their own past sessions. Listing is not disclosure, and nobody else's list is readable."""
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from backend_M18_Integrity import db
from backend_M18_Integrity.app import app
from backend_M18_Integrity.tables import M18Session


def student(cid):
    return {"X-Role": "student", "X-Candidate-Id": cid}


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def open_(client, cid, mode, consent=False):
    return client.post("/v1/integrity/sessions", json={"candidate_id": cid, "mode": mode, "consent": consent},
                       headers=student(cid)).json()["session_id"]


def listed(client, cid, asking=None):
    return client.get(f"/v1/integrity/candidates/{cid}/sessions", headers=student(asking or cid))


def test_own_sessions_newest_first_with_flags_and_band(client):
    cid = "list-" + uuid.uuid4().hex
    first = open_(client, cid, "self_assessed")
    second = open_(client, cid, "proctored", consent=True)
    open_(client, cid, "practice")
    client.post(f"/v1/integrity/{first}/telemetry", headers=student(cid),
                json={"events": [{"kind": "blur", "at_ms": 1000, "duration_ms": 30_000}]})

    got = listed(client, cid).json()

    assert [(s["session_id"], s["mode"], s["flags"]) for s in got] == [(second, "proctored", 0),
                                                                       (first, "self_assessed", 1)]
    assert got[0]["band"] == "clean" and got[1]["band"] == "minor_anomalies"
    assert all(s["created_at"] for s in got)


@pytest.mark.gate
def test_another_student_cannot_list_them(client):
    assert listed(client, "somebody-1", asking="somebody-2").status_code == 403


def test_same_clock_tick_keeps_newest_session_first(client):
    cid = "tick-" + uuid.uuid4().hex
    first = open_(client, cid, "self_assessed")
    second = open_(client, cid, "self_assessed")
    with Session(db.engine) as s:
        earlier = s.get(M18Session, uuid.UUID(first))
        later = s.get(M18Session, uuid.UUID(second))
        later.created_at = earlier.created_at
        s.commit()
    assert [row["session_id"] for row in listed(client, cid).json()] == [second, first]


def test_listing_is_not_disclosure(client):
    cid = "list-" + uuid.uuid4().hex
    sid = open_(client, cid, "self_assessed")
    listed(client, cid)
    with Session(db.engine) as s:
        assert s.get(M18Session, uuid.UUID(sid)).disclosed_to_student_at is None
