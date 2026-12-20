"""`GET /v1/deps`: the one path every module serves, which the System page asks of each."""
from fastapi.testclient import TestClient

from backend_M18_Integrity.app import app


def test_deps_lists_both_upstreams_and_neither_is_required():
    with TestClient(app) as client:
        r = client.get("/v1/deps")
    assert r.status_code == 200, r.text
    by_id = {d["module_id"]: d for d in r.json()}
    assert set(by_id) == {"M06", "M11"}
    assert all(d["required"] is False for d in by_id.values())
    # What is skipped when one is down is said, not left blank (rule 5).
    assert all(d["on_missing"] for d in by_id.values())
    assert all(isinstance(d["available"], bool) for d in by_id.values())
