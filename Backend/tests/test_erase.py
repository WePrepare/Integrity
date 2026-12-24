"""Settings, "Delete everything", reaches this module (25 December 2026). It kept a student's rows and had no route."""
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, func
from sqlmodel import Session, SQLModel, create_engine, select

from backend_M18_Integrity import store
from backend_M18_Integrity import tables as t
from backend_M18_Integrity.app import app

RIYA, ASHA = "erase-riya", "erase-asha"


def headers(role, cid):
    return {"X-Role": role, "X-Candidate-Id": cid}


@pytest.fixture()
def db():
    """A database of its own that checks references, as Postgres does, so a wrong order fails here."""
    engine = create_engine("sqlite://")
    event.listen(engine, "connect", lambda c, _: c.execute("PRAGMA foreign_keys=ON"))
    SQLModel.metadata.create_all(engine)
    with Session(engine) as s:
        yield s


def counts(db):
    return {name: db.exec(select(func.count()).select_from(table)).one()
            for name, table in SQLModel.metadata.tables.items() if name.startswith("m18_")}


def seed(db, cid):
    """One row in every table for this student."""
    sitting = t.M18Session(candidate_id=cid, mode="proctored")
    db.add(sitting)
    db.commit()
    signal = t.M18Signal(id=uuid.uuid4(), session_id=sitting.id, kind="paste", at_ms=0, severity="info", confidence=1)
    db.add(signal)
    db.commit()
    db.add_all([
        t.M18InterviewLink(session_id=sitting.id, interview_id=uuid.uuid4()),
        t.M18ReprobeOutcome(signal_id=signal.id, session_id=sitting.id, answered_well=True),
        t.M18Event(session_id=sitting.id, kind="paste", at_ms=0),
        t.M18Appeal(signal_id=signal.id, session_id=sitting.id, candidate_id=cid, statement="it was my own note"),
        t.M18Latency(session_id=sitting.id, candidate_id=cid, turn_id="t", difficulty="easy", ttft_ms=900),
        t.M18Coverage(session_id=sitting.id, collector="paste_editor"),
    ])
    db.commit()


@pytest.mark.gate
def test_every_table_loses_this_students_rows_and_nobody_elses(db):
    seed(db, RIYA)
    seed(db, ASHA)
    assert set(counts(db).values()) == {2}, "a table was added: seed it here and erase it"

    store.erase_candidate(db, RIYA)

    assert set(counts(db).values()) == {1}
    assert store.erase_candidate(db, RIYA) == 0


@pytest.mark.gate
def test_only_the_student_or_an_administrator_may_ask():
    with TestClient(app) as client:
        ask = lambda role, cid: client.delete(f"/v1/integrity/candidate/{RIYA}", headers=headers(role, cid)).status_code  # noqa: E731
        assert ask("student", ASHA) == 403
        assert ask("tpo", ASHA) == 403
        assert ask("student", RIYA) == 200
        assert ask("admin", ASHA) == 200
        assert client.delete(f"/v1/integrity/candidate/{RIYA}").status_code in (401, 403)
