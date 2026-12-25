"""Appeals (spec 6.9, FR-18.17, EC-18.11, EC-18.12): free to make, decided by a person who must explain,
never a penalty."""
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from ai_core import service
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from backend_M18_Integrity import appeals as rules
from backend_M18_Integrity import db
from backend_M18_Integrity.app import app
from backend_M18_Integrity.tables import M18Appeal

RIYA, ASHA = "riya-0001", "asha-0002"
STUDENT = {"X-Role": "student", "X-Candidate-Id": RIYA}
OTHER = {"X-Role": "student", "X-Candidate-Id": ASHA}
ADMIN = {"X-Role": "admin", "X-Candidate-Id": "reviewer-1"}
OFFICER = {"X-Role": "placement_officer", "X-Candidate-Id": "officer-1"}
SERVICE = {"X-Service-Secret": service.secret()}
CODE = "def lookup(table, key):\n    return table.get(key)\n\nprint(lookup({1: 2}, 1))\n"
GOOD_NOTE = "The paste matches code you had not written earlier, and the walk-through did not cover lines 2 to 4."


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def proctored(client, *, paste_too=True):
    """A proctored session with a 30 s blur and (optionally) an external paste: two kinds at medium."""
    body = {"candidate_id": RIYA, "mode": "proctored", "consent": True}
    sid = client.post("/v1/integrity/sessions", json=body, headers=STUDENT).json()["session_id"]
    client.post(f"/v1/integrity/{sid}/telemetry", headers=STUDENT,
                json={"events": [{"kind": "blur", "at_ms": 3000, "duration_ms": 30000}]})
    if paste_too:
        client.post("/v1/integrity/pastes", headers=SERVICE, json={"session_id": sid, "at_ms": 9000, "text": CODE})
    return sid


def record(client, sid):
    return client.get(f"/v1/integrity/{sid}", headers=STUDENT).json()


def signal_id(client, sid, kind="external_paste"):
    return next(s["id"] for s in record(client, sid)["signals"] if s["kind"] == kind)


def appeal(client, sid_, statement="I wrote that function earlier in a scratch file.", headers=STUDENT):
    return client.post(f"/v1/integrity/signals/{sid_}/appeal", headers=headers, json={"statement": statement})


def resolve(client, appeal_id, outcome="upheld", note=GOOD_NOTE, headers=ADMIN):
    url = f"/v1/integrity/appeals/{appeal_id}/resolve"
    return client.post(url, headers=headers, json={"outcome": outcome, "note": note})


# ---- the rules -------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("start,expected_weekday", [
    (datetime(2026, 11, 13, 10, tzinfo=UTC), 1),     # Friday -> Tuesday
    (datetime(2026, 11, 16, 10, tzinfo=UTC), 2),     # Monday -> Wednesday
    (datetime(2026, 11, 14, 10, tzinfo=UTC), 1),     # Saturday -> Tuesday
])
def test_two_working_days_skip_the_weekend(start, expected_weekday):
    due = rules.due_by(start)
    assert due.weekday() == expected_weekday and due.hour == 10


def test_overdue_only_after_the_due_time():
    sub = datetime(2026, 11, 16, 10, tzinfo=UTC)
    assert not rules.overdue(sub, sub + timedelta(days=2)) and rules.overdue(sub, sub + timedelta(days=2, hours=1))


def test_naive_database_times_are_read_as_utc():
    assert rules.due_by(datetime(2026, 11, 16, 10)) == rules.due_by(datetime(2026, 11, 16, 10, tzinfo=UTC))


def test_a_reason_is_required_for_either_outcome():
    assert rules.explains("upheld", GOOD_NOTE) and rules.explains("dismissed", GOOD_NOTE)
    assert not rules.explains("dismissed", "no") and not rules.explains("dismissed", "   " * 20)
    assert not rules.explains("maybe", GOOD_NOTE)


# ---- filing ----------------------------------------------------------------------------------------------------------
def test_filing_marks_the_flag_appealed_and_changes_nothing_else(client):
    sid = proctored(client)
    before = record(client, sid)
    got = appeal(client, signal_id(client, sid))
    assert got.status_code == 201 and got.json()["status"] == "pending" and got.json()["cost_of_appealing"] == "none"
    assert got.json()["due_by"] and "reviewer_id" not in got.json()
    after = record(client, sid)
    assert [s["resolution"] for s in after["signals"] if s["kind"] == "external_paste"] == ["appealed"]
    assert after["band"] == before["band"]                                   # appealing moves no band
    assert len(after["signals"]) == len(before["signals"])                   # and adds no signal


def test_a_flag_can_be_appealed_once(client):
    sid = proctored(client)
    s = signal_id(client, sid)
    assert appeal(client, s).status_code == 201
    assert appeal(client, s).status_code == 409


def test_self_assessed_flags_have_no_one_to_appeal_to(client):
    body = {"candidate_id": RIYA, "mode": "self_assessed"}
    sid = client.post("/v1/integrity/sessions", json=body, headers=STUDENT).json()["session_id"]
    client.post("/v1/integrity/pastes", headers=SERVICE, json={"session_id": sid, "at_ms": 9000, "text": CODE})
    r = appeal(client, signal_id(client, sid))
    assert r.status_code == 409 and "only ever seen by you" in r.json()["detail"]


@pytest.mark.gate
def test_only_the_students_own_flag_can_be_appealed_and_unknown_ids_look_unknown(client):
    sid = proctored(client)
    s = signal_id(client, sid)
    assert appeal(client, s, headers=OTHER).status_code == 403
    assert appeal(client, str(uuid4())).status_code == 404
    assert client.get(f"/v1/integrity/{sid}/appeals", headers=OTHER).status_code == 403


def test_an_empty_or_enormous_statement_is_refused(client):
    s = signal_id(client, proctored(client))
    assert appeal(client, s, statement="").status_code == 422
    assert appeal(client, s, statement="x" * (rules.MAX_STATEMENT_CHARS + 1)).status_code == 422


# ---- the reviewer's side ---------------------------------------------------------------------------------------------
@pytest.mark.gate
def test_only_an_admin_sees_the_queue_or_decides(client):
    sid = proctored(client)
    a = appeal(client, signal_id(client, sid)).json()
    for who in (STUDENT, OFFICER, {"X-Role": "researcher", "X-Candidate-Id": "r-1"}):
        assert client.get("/v1/integrity/appeals/queue", headers=who).status_code == 403
        assert resolve(client, a["id"], headers=who).status_code == 403
    assert client.get("/v1/integrity/appeals/queue", headers={}).status_code == 401
    # Refused either way; the owner guard may answer before the role check does.
    assert resolve(client, a["id"], headers={}).status_code in (401, 403)


def test_the_queue_shows_the_flag_its_evidence_and_the_statement_together_oldest_first(client):
    sid = proctored(client)
    a = appeal(client, signal_id(client, sid), statement="It was my own scratch code.").json()
    with Session(db.engine) as d:                                           # make it the oldest, and late
        row = d.get(M18Appeal, __import__("uuid").UUID(a["id"]))
        row.submitted_at = datetime.now(UTC) - timedelta(days=10)
        d.add(row)
        d.commit()
    queue = client.get("/v1/integrity/appeals/queue", headers=ADMIN).json()
    mine = next(q for q in queue if q["id"] == a["id"])
    assert queue[0]["id"] == a["id"]                                        # oldest first
    assert mine["statement"] == "It was my own scratch code." and mine["overdue"] is True
    assert mine["signal"]["kind"] == "external_paste" and mine["signal"]["evidence"]
    assert mine["signal"]["resolution"] == "appealed" and mine["other_signals"] == 1


def test_a_flag_that_says_a_person_will_read_it_is_on_a_persons_list(client):
    sid = proctored(client)
    assert {s["action_taken"] for s in record(client, sid)["signals"]} == {"human_review"}
    for who in (STUDENT, OFFICER):
        assert client.get("/v1/integrity/reviews/queue", headers=who).status_code == 403
    mine = next(r for r in client.get("/v1/integrity/reviews/queue", headers=ADMIN).json() if r["session_id"] == sid)
    assert {s["kind"] for s in mine["signals"]} == {"focus_loss", "external_paste"} and mine["signals"][0]["evidence"]
    assert client.delete(f"/v1/integrity/{sid}", headers=STUDENT).status_code == 204
    assert sid not in {r["session_id"] for r in client.get("/v1/integrity/reviews/queue", headers=ADMIN).json()}


def test_a_self_check_never_says_a_person_will_read_it(client):
    body = {"candidate_id": RIYA, "mode": "self_assessed"}
    sid = client.post("/v1/integrity/sessions", json=body, headers=STUDENT).json()["session_id"]
    client.post(f"/v1/integrity/{sid}/telemetry", headers=STUDENT,
                json={"events": [{"kind": "blur", "at_ms": 3000, "duration_ms": 30000}]})
    client.post("/v1/integrity/pastes", headers=SERVICE, json={"session_id": sid, "at_ms": 9000, "text": CODE})
    signals = record(client, sid)["signals"]
    assert len(signals) == 2 and "human_review" not in {s["action_taken"] for s in signals}
    assert sid not in {r["session_id"] for r in client.get("/v1/integrity/reviews/queue", headers=ADMIN).json()}


def test_a_decision_needs_a_reason_the_student_can_use(client):
    a = appeal(client, signal_id(client, proctored(client))).json()
    assert resolve(client, a["id"], note="no").status_code == 422
    assert resolve(client, a["id"], outcome="maybe").status_code == 422
    assert client.get("/v1/integrity/appeals/queue", headers=ADMIN).json()                       # still pending


@pytest.mark.gate
def test_ec_18_11_the_student_was_right_flag_dismissed_band_recomputed_student_told(client):
    sid = proctored(client)
    before = record(client, sid)
    assert before["band"] == "review_recommended" or before["band"] == "minor_anomalies"
    assert {s["action_taken"] for s in before["signals"]} == {"human_review"}
    a = appeal(client, signal_id(client, sid)).json()
    note = "Your scratch file shows the function: the paste was your own code."
    done = resolve(client, a["id"], "upheld", note).json()
    assert done["status"] == "upheld" and done["resolved_at"] and "reviewer_id" not in done
    after = record(client, sid)
    paste = next(s for s in after["signals"] if s["kind"] == "external_paste")
    assert paste["resolution"] == "dismissed" and paste["action_taken"] == "none"
    focus = next(s for s in after["signals"] if s["kind"] == "focus_loss")
    assert focus["action_taken"] == "noted"                                 # nothing now justifies asking a person
    assert after["band"] != "review_recommended"
    assert len(after["signals"]) == 2                                       # a flag is dismissed, not deleted
    mine = client.get(f"/v1/integrity/{sid}/appeals", headers=STUDENT).json()
    assert mine[0]["reviewer_note"].startswith("Your scratch file") and mine[0]["status"] == "upheld"


@pytest.mark.gate
def test_ec_18_12_the_student_was_wrong_flag_stands_explained_and_no_penalty(client):
    sid = proctored(client)
    before = record(client, sid)
    a = appeal(client, signal_id(client, sid)).json()
    done = resolve(client, a["id"], "dismissed", GOOD_NOTE).json()
    assert done["status"] == "dismissed" and done["reviewer_note"] == GOOD_NOTE
    after = record(client, sid)
    paste = next(s for s in after["signals"] if s["kind"] == "external_paste")
    assert paste["resolution"] == "upheld"                                  # the flag stands
    assert after["band"] == before["band"] and len(after["signals"]) == len(before["signals"])   # no extra penalty
    assert {s["kind"] for s in after["signals"]} == {s["kind"] for s in before["signals"]}
    assert client.get(f"/v1/integrity/{sid}/appeals", headers=STUDENT).json()[0]["cost_of_appealing"] == "none"


def test_a_decided_appeal_cannot_be_decided_again_and_leaves_the_queue(client):
    a = appeal(client, signal_id(client, proctored(client))).json()
    assert resolve(client, a["id"]).status_code == 200
    assert resolve(client, a["id"], "dismissed").status_code == 409
    assert a["id"] not in {q["id"] for q in client.get("/v1/integrity/appeals/queue", headers=ADMIN).json()}


def test_a_student_cannot_decide_their_own_appeal(client):
    a = appeal(client, signal_id(client, proctored(client))).json()
    assert resolve(client, a["id"], headers=STUDENT).status_code == 403
    assert client.get(f"/v1/integrity/{a['id']}/appeals", headers=STUDENT).status_code in (404, 422)


def test_a_dismissed_flag_no_longer_counts_toward_the_band():
    from backend_M18_Integrity import bands
    from backend_M18_Integrity.models import IntegrityEvidence, IntegritySignal
    ev = [IntegrityEvidence(kind="event_log", t_start_ms=0, t_end_ms=1, description="x")]

    def mk(**kw):
        return IntegritySignal(id=uuid4(), session_id=uuid4(), kind="external_paste", at_ms=0, severity="high",
                               confidence=1.0, evidence=ev, **kw)
    assert bands.band_for([mk()]) == "review_recommended"
    assert bands.band_for([mk(resolution="dismissed")]) == "clean"
    assert bands.band_for([mk(resolution="upheld")]) == "review_recommended"      # a flag that stood still counts


@pytest.mark.gate
def test_deleting_a_session_deletes_its_appeals(client):
    sid = proctored(client)
    a = appeal(client, signal_id(client, sid)).json()
    assert client.delete(f"/v1/integrity/{sid}", headers=STUDENT).status_code == 204
    with Session(db.engine) as d:
        assert not d.exec(select(M18Appeal).where(M18Appeal.id == __import__("uuid").UUID(a["id"]))).all()
