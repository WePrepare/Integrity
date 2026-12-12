import ast
import json
from pathlib import Path
from uuid import uuid4

import pytest
from pydantic import ValidationError

from backend_M18_Integrity import bands, config, modes
from backend_M18_Integrity.models import IntegrityEvidence, IntegritySignal, SessionIntegrity

PKG = Path(bands.__file__).parent


def signal(severity="medium", confidence=1.0, gated=False, evidence=True):
    ev = [IntegrityEvidence(kind="event_log", t_start_ms=0, t_end_ms=10, description="Window lost focus for 4 s")]
    return IntegritySignal(id=uuid4(), session_id=uuid4(), kind="focus_loss", at_ms=0, severity=severity,
                           confidence=confidence, evidence=ev if evidence else [], quality_gated=gated)


@pytest.mark.gate
def test_practice_mode_collects_and_stores_nothing():
    p = modes.policy("practice")
    assert not (p.collects_telemetry or p.stores_signals or p.visible_to_institution or p.produces_attestation)
    assert modes.may_store("practice", consented=True) is False


def test_proctored_needs_consent_to_store():
    assert modes.may_store("proctored") is False and modes.may_store("proctored", consented=True) is True


def test_self_assessed_is_never_visible_to_the_institution():
    assert modes.policy("self_assessed").visible_to_institution is False


def test_a_signal_without_evidence_is_refused():
    with pytest.raises(ValidationError):
        signal(evidence=False)


def test_bands_are_graded_and_gated_signals_are_suppressed():
    assert bands.band_for([]) == "clean"
    assert bands.band_for([signal("medium", gated=True)] * 5) == "clean"
    assert bands.band_for([signal("low")]) == "minor_anomalies"
    assert bands.band_for([signal("low", confidence=0.5)]) == "minor_anomalies"
    assert bands.band_for([signal("high")] * 2) == "strong_anomalies"


@pytest.mark.gate
def test_fr_18_14_no_code_path_from_signals_to_a_score():
    """Architectural separation (build day 3): no import of a scoring module, no score field."""
    banned = ("score", "scoring", "evaluation", "rubric")
    for f in PKG.glob("*.py"):
        for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            assert not any(b in n.lower() for n in names for b in banned), (f.name, names)
    fields = set(IntegritySignal.model_fields) | set(SessionIntegrity.model_fields)
    assert not any("score" in f for f in fields)


def test_manifest_ports_and_optional_upstreams():
    m = json.loads(Path(config.MODULE_JSON).read_text())
    assert m["ports"] == {"backend": 8118, "frontend": 5218} and config.PORT == 8118
    assert all(d["required"] is False and len(d["on_missing"].split()) >= 8 for d in m["depends_on"])
