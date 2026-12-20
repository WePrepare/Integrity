"""Upstream probing — `module.json` `depends_on`.

Rule 5 of this module: a missing upstream narrows scope and says so. Neither
upstream is `required`: probe-collapse checks wait for M06 and the speaker check
waits for M11, and every telemetry signal still works without them. This registry
is what `GET /v1/deps` reports, so the System page can show which one is down.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from ai_core.dependencies import DependencyRegistry

MANIFEST = Path(__file__).resolve().parents[2] / "module.json"


@lru_cache(maxsize=1)
def deps() -> DependencyRegistry:
    return DependencyRegistry.from_manifest(MANIFEST)


def reload() -> None:
    deps.cache_clear()


__all__ = ["MANIFEST", "deps", "reload"]
