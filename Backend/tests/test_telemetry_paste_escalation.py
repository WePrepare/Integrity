"""Focus-loss, paste classification and escalation (spec 6.3, 6.5): facts graded honestly, a person asked only when two
independent kinds agree, and the pasted code never kept."""
import re
from pathlib import Path
from uuid import uuid4

import pytest
from ai_core import service
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from backend_M18_Integrity import db, escalation, paste, telemetry
from backend_M18_Integrity.app import app
from backend_M18_Integrity.models import IntegrityEvidence, IntegritySignal
from backend_M18_Integrity.tables import M18Event, M18Signal

RIYA = "riya-0001"
SERVICE = {"X-Service-Secret": service.secret()}
STUDENT = {"X-Role": "student", "X-Candidate-Id": RIYA}
CODE = "def lookup(table, key):\n    return table.get(key)\n\nprint(lookup({1: 2}, 1))\n"


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def sid(client, mode="self_assessed", consent=False):
    body = {"candidate_id": RIYA, "mode": mode, "consent": consent}
    return client.post("/v1/integrity/sessions", json=body, headers=STUDENT).json()["session_id"]


def sig(kind="focus_loss", severity="medium", **kw):
    ev = [IntegrityEvidence(kind="event_log", t_start_ms=0, t_end_ms=1, description="x")]
    return IntegritySignal(id=uuid4(), session_id=uuid4(), kind=kind, at_ms=0, severity=severity, confidence=1.0,
                           evidence=ev, **kw)


# ---- focus loss ------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("ms,expected", [(0, "info"), (4999, "info"), (5000, "low"), (20000, "low"),
                                         (20001, "medium")])
def test_focus_severity_follows_the_spec_bands(ms, expected):
    assert telemetry.focus_severity(ms) == expected


def test_a_two_second_notification_blur_is_info_and_noted():
    got = telemetry.focus_signals(uuid4(), [{"kind": "blur", "at_ms": 1000, "duration_ms": 2000}])
    assert [(s.severity, s.action_taken) for s in got] == [("info", "noted")]
    assert got[0].evidence[0].t_end_ms == 3000 and "2 seconds" in got[0].evidence[0].description


def test_blur_length_is_measured_to_the_next_focus_and_never_invented():
    ev = [{"kind": "blur", "at_ms": 1000}, {"kind": "focus", "at_ms": 9000},
          {"kind": "blur", "at_ms": 20000}]                                     # never came back in this batch
    got = telemetry.focus_signals(uuid4(), ev)
    assert [(s.at_ms, s.duration_ms) for s in got] == [(1000, 8000)]


def test_focus_alone_never_escalates_however_long():
    assert escalation.escalating([sig("focus_loss", "medium")] * 5) == []


# ---- paste -----------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text,kw,expected", [
    ("x = 1", {}, "ignore"),                                                   # < 40 chars
    (CODE, {"scaffold": [CODE]}, "scaffold"),
    ("def lookup(table, key):", {"scaffold": ["def lookup(table, key):\n    pass"]}, "ignore"),   # short
    (CODE, {"earlier": "intro\n" + CODE + "\nmore"}, "internal"),              # EC-18.6: their own earlier code
    (CODE, {}, "external"),
    (CODE, {"earlier": CODE.replace("table", "t")}, "external"),
])
def test_paste_classes(text, kw, expected):
    assert paste.classify_paste(text, **kw) == expected


def test_whitespace_differences_do_not_hide_a_scaffold_or_internal_paste():
    spaced = CODE.replace("    ", "\t").replace("\n", "\r\n")
    assert paste.classify_paste(spaced, scaffold=[CODE]) == "scaffold"
    assert paste.classify_paste(spaced, earlier=CODE) == "internal"


def test_external_paste_is_medium_with_a_reprobe_and_says_how_much_not_what():
    kind, s = paste.paste_signal(uuid4(), 5000, CODE)
    assert kind == "external" and s.severity == "medium" and s.action_taken == "re_probe_scheduled"
    assert "4 lines" in s.evidence[0].description and "def lookup" not in s.evidence[0].description


# ---- escalation ------------------------------------------------------------------------------------------------------
def test_one_kind_however_many_times_is_not_enough():
    assert escalation.escalating([sig("external_paste")] * 3) == []


def test_two_independent_kinds_at_medium_ask_for_a_person():
    got = escalation.escalating([sig("focus_loss"), sig("external_paste"), sig("focus_loss", "low")])
    assert {s.kind for s in got} == {"focus_loss", "external_paste"} and len(got) == 2   # the low one is not cited


def test_a_cleared_dismissed_or_suppressed_signal_does_not_count():
    for kw in ({"resolution": "cleared_by_reprobe"}, {"resolution": "dismissed"}, {"quality_gated": True}):
        assert escalation.escalating([sig("focus_loss"), sig("external_paste", **kw)]) == []


def test_one_high_speaker_mismatch_needs_good_audio():
    s = sig("speaker_mismatch", "high")
    assert escalation.escalating([s]) == []
    assert escalation.escalating([s], audio_quality_good=True) == [s]
    assert escalation.escalating([sig("multi_face", "high")], audio_quality_good=True) == []   # only the speaker check


# ---- on the wire -----------------------------------------------------------------------------------------------------
def post_paste(client, session_id, text=CODE, **kw):
    return client.post("/v1/integrity/pastes", headers=SERVICE,
                       json={"session_id": session_id, "at_ms": 7000, "text": text, **kw})


def test_a_long_blur_in_telemetry_becomes_a_disclosed_signal(client):
    s = sid(client)
    r = client.post(f"/v1/integrity/{s}/telemetry", headers=STUDENT,
                    json={"events": [{"kind": "blur", "at_ms": 3000, "duration_ms": 30000}]}).json()
    assert r == {"stored": 1, "signals": 1}
    got = client.get(f"/v1/integrity/{s}", headers=STUDENT).json()
    assert got["signals"][0]["kind"] == "focus_loss" and got["signals"][0]["severity"] == "medium"
    assert got["signals"][0]["action_taken"] == "noted" and got["band"] == "minor_anomalies"
    retry = client.post(f"/v1/integrity/{s}/telemetry", headers=STUDENT,
                        json={"events": [{"kind": "blur", "at_ms": 3000, "duration_ms": 30000}]}).json()
    assert retry["signals"] == 0                                               # a retried batch adds no second signal


def test_external_paste_route_stores_a_signal_and_returns_the_probe_but_never_the_code(client):
    s = sid(client)
    r = post_paste(client, s)
    assert r.status_code == 201 and r.json()["class"] == "external" and r.json()["probe"]["prompt"]
    with Session(db.engine) as d:
        blob = " ".join(str(x.model_dump()) for x in d.exec(select(M18Signal)).all()) + \
               " ".join(str(x.model_dump()) for x in d.exec(select(M18Event)).all())
    assert "def lookup" not in blob and "table.get" not in blob                # the code is read, never kept


def test_scaffold_and_internal_pastes_store_nothing(client):
    s = sid(client)
    assert post_paste(client, s, scaffold=[CODE]).json() == {"stored": False, "class": "scaffold"}
    assert post_paste(client, s, earlier=CODE).json() == {"stored": False, "class": "internal"}
    assert client.get(f"/v1/integrity/{s}", headers=STUDENT).json()["signals"] == []


def test_paste_route_needs_the_service_secret_and_ignores_practice(client):
    s = sid(client)
    assert client.post("/v1/integrity/pastes", headers=STUDENT,
                       json={"session_id": s, "at_ms": 1, "text": CODE}).status_code in (401, 403)
    assert post_paste(client, str(uuid4())).status_code == 202                  # no row: practice keeps nothing


@pytest.mark.gate
def test_a_long_blur_plus_an_external_paste_asks_for_a_person_and_the_student_sees_why(client):
    s = sid(client, "proctored", consent=True)
    client.post(f"/v1/integrity/{s}/telemetry", headers=STUDENT,
                json={"events": [{"kind": "blur", "at_ms": 3000, "duration_ms": 30000}]})
    assert client.get(f"/v1/integrity/{s}", headers=STUDENT).json()["signals"][0]["action_taken"] == "noted"
    post_paste(client, s)
    got = client.get(f"/v1/integrity/{s}", headers=STUDENT).json()
    assert {x["kind"]: x["action_taken"] for x in got["signals"]} == {"focus_loss": "human_review",
                                                                      "external_paste": "human_review"}
    assert all(x["evidence"] for x in got["signals"])                          # AC-18.2: nothing without evidence
    assert got["disclosed_to_student_at"] is not None                          # AC-18.3: they read it themselves
    assert not any("score" in k for k in got)


@pytest.mark.gate
def test_ac_18_4_no_ai_text_classifier_anywhere_in_the_pipeline():
    banned = re.compile(r"detectgpt|gptzero|binoculars|ai[_ ]?generated|perplexity|openai|ai[_ ]?text[_ ]?detect", re.I)
    for f in Path(paste.__file__).parent.glob("*.py"):
        text = f.read_text(encoding="utf-8")
        text = re.sub(r'""".*?"""', "", text, flags=re.S)                      # the docstrings may name what we refuse
        assert not banned.search(text), f.name
