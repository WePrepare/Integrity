"""Mode gating (spec 6.1): the first and most important rule, enforced where collection starts."""
from __future__ import annotations

from dataclasses import dataclass

from .models import Mode


@dataclass(frozen=True)
class ModePolicy:
    collects_telemetry: bool
    stores_signals: bool
    needs_consent: bool
    visible_to_institution: bool
    produces_attestation: bool


POLICIES: dict[str, ModePolicy] = {
    "practice": ModePolicy(False, False, False, False, False),
    "self_assessed": ModePolicy(True, True, False, False, False),
    "proctored": ModePolicy(True, True, True, True, True),
}


def policy(mode: Mode) -> ModePolicy:
    return POLICIES[mode]


def may_store(mode: Mode, *, consented: bool = False) -> bool:
    p = policy(mode)
    return p.stores_signals and (consented or not p.needs_consent)
