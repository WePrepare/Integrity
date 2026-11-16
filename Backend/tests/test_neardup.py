"""Near-duplicate matching against known answers (FR-18.9, Trap 3): a factual match, never an AI-text guess."""
from uuid import UUID, uuid4

import pytest
from ai_core import service
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from backend_M18_Integrity import db
from backend_M18_Integrity import neardup as nd
from backend_M18_Integrity.app import app
from backend_M18_Integrity.tables import M18Signal

SERVICE = {"X-Service-Secret": service.secret()}
STUDENT = {"X-Role": "student", "X-Candidate-Id": "riya-0001"}
MODEL = ("A hash map stores each key in a bucket chosen by hashing the key so lookup is constant time on average "
         "because collisions are rare when the table is resized as it fills and each bucket stays short enough to scan "
         "quickly which is why it beats a sorted list for membership checks")
OTHER = ("A binary search tree keeps its keys in order so you can walk them in sorted sequence and find the smallest "
         "or largest quickly and it supports range queries which a hash table cannot do without extra work and sorting")
REF = nd.Reference("ans-hash", "the published answer for Hash Maps", MODEL)


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def session(client, mode="proctored"):
    body = {"candidate_id": "riya-0001", "mode": mode, "consent": mode == "proctored"}
    return client.post("/v1/integrity/sessions", json=body, headers=STUDENT).json()["session_id"]


def check(client, sid, text, refs=None, turn=None):
    body = {"session_id": sid, "turn_id": turn or str(uuid4()), "at_ms": 5000, "text": text,
            "references": refs if refs is not None else [{"id": "ans-hash", "label": REF.label, "text": MODEL}]}
    return client.post("/v1/integrity/duplicates", headers=SERVICE, json=body)


# ---- the rules -------------------------------------------------------------------------------------------------------
def test_a_copied_answer_matches_and_names_what_it_matched():
    m = nd.best_match(MODEL, [REF])
    assert m and m.containment == 1.0 and m.reference.id == "ans-hash"


def test_a_lightly_edited_copy_still_matches():
    edited = MODEL.replace("quickly which is why", "fast and that is why")
    assert nd.best_match(edited, [REF]) is not None


def test_a_different_answer_to_the_same_topic_does_not_match():
    assert nd.best_match(OTHER, [REF]) is None
    own = ("I would use a dictionary here because I only need to look things up by key and I do not care about the "
           "order of the items so the average cost stays constant and memory is fine for this input size")
    assert nd.best_match(own, [REF]) is None


def test_a_short_answer_says_nothing_even_when_it_is_a_substring():
    assert nd.best_match("Lookup is constant time on average.", [REF]) is None


def test_the_best_of_several_references_wins_and_empty_ones_are_skipped():
    refs = [nd.Reference("o", "other", OTHER), nd.Reference("empty", "empty", "  "), REF]
    assert nd.best_match(MODEL, refs).reference.id == "ans-hash"


def test_punctuation_and_case_do_not_hide_a_copy():
    noisy = MODEL.upper().replace(" ", ",  ")
    assert nd.best_match(noisy, [REF]) is not None


def test_is_deterministic():
    assert nd.best_match(MODEL, [REF]) == nd.best_match(MODEL, [REF])


# ---- through the service ---------------------------------------------------------------------------------------------
def test_a_match_is_a_medium_signal_that_asks_the_student_to_explain_it_and_is_not_a_verdict(client):
    sid = session(client)
    r = check(client, sid, MODEL)
    got = r.json()
    assert r.status_code == 201 and got["match"] == {"reference_id": "ans-hash", "containment": 1.0}
    sig = got["signal"]
    assert sig["kind"] == "near_duplicate" and sig["severity"] == "medium"
    assert sig["action_taken"] == "re_probe_scheduled" and got["probe"]["prompt"].startswith("Walk me through")
    assert "100%" in sig["evidence"][0]["description"] and "Hash Maps" in sig["evidence"][0]["description"]
    desc = sig["evidence"][0]["description"].lower()
    assert not any(w in desc for w in ("cheat", "plagiar", "copied", "ai-generated", "ai generated"))


@pytest.mark.gate
def test_neither_the_answer_nor_the_reference_text_is_ever_stored(client):
    sid = session(client)
    check(client, sid, MODEL)
    with Session(db.engine) as d:
        rows = d.exec(select(M18Signal).where(M18Signal.session_id == UUID(sid))).all()
    assert rows
    blob = repr([r.__dict__ for r in rows])
    assert "bucket chosen by hashing" not in blob and "constant time on average" not in blob


def test_no_match_stores_nothing_and_says_so(client):
    sid = session(client)
    r = check(client, sid, OTHER)
    assert r.status_code == 200 and r.json() == {"stored": False, "match": None}
    assert client.get(f"/v1/integrity/{sid}", headers=STUDENT).json()["signals"] == []


def test_a_retried_check_adds_nothing(client):
    sid, turn = session(client), str(uuid4())
    assert check(client, sid, MODEL, turn=turn).status_code == 201
    again = check(client, sid, MODEL, turn=turn)
    assert again.status_code == 200 and again.json()["stored"] is False
    assert len(client.get(f"/v1/integrity/{sid}", headers=STUDENT).json()["signals"]) == 1


@pytest.mark.gate
def test_practice_keeps_nothing(client):
    sid = session(client, mode="practice")
    r = check(client, sid, MODEL)
    assert r.status_code == 202 and r.json()["stored"] is False


@pytest.mark.gate
def test_only_the_service_can_ask(client):
    body = {"session_id": str(uuid4()), "turn_id": str(uuid4()), "at_ms": 1, "text": MODEL, "references": []}
    assert client.post("/v1/integrity/duplicates", json=body).status_code in (401, 403)
    assert client.post("/v1/integrity/duplicates", json=body, headers=STUDENT).status_code in (401, 403)


def test_a_match_alone_does_not_ask_for_a_person_but_with_a_second_kind_it_does(client):
    sid = session(client)
    check(client, sid, MODEL)
    rec = client.get(f"/v1/integrity/{sid}", headers=STUDENT).json()
    assert {s["action_taken"] for s in rec["signals"]} == {"re_probe_scheduled"}
    client.post(f"/v1/integrity/{sid}/telemetry", headers=STUDENT,
                json={"events": [{"kind": "blur", "at_ms": 3000, "duration_ms": 30000}]})
    rec = client.get(f"/v1/integrity/{sid}", headers=STUDENT).json()
    assert {s["kind"]: s["action_taken"] for s in rec["signals"]}["near_duplicate"] == "human_review"


def test_too_many_or_too_long_references_are_refused(client):
    sid = session(client)
    many = [{"id": str(i), "label": "x", "text": MODEL} for i in range(nd.MAX_REFERENCES + 1)]
    assert check(client, sid, MODEL, refs=many).status_code == 422
    huge = [{"id": "x", "label": "x", "text": "a " * nd.MAX_TEXT_CHARS}]
    assert check(client, sid, MODEL, refs=huge).status_code == 422
