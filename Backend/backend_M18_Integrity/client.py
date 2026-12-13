"""What a host module (M06, M07) imports to send M18 its signals. Every call is best-effort.

A missing or slow M18 narrows what is watched and says so (``None``); it never breaks the interview or the editor
(CLAUDE.md rule 5). Nothing here returns a score, and nothing sent is an AI-text judgement (FR-18.19).
Practice sessions are answered with 202 by the server, so a host does not need to know the mode.
"""
from __future__ import annotations

import logging
from typing import Any, Protocol
from uuid import UUID

log = logging.getLogger("m18.client")
SECRET_HEADER = "X-Service-Secret"


class _Http(Protocol):
    def post(self, url: str, *, json: Any = None, headers: Any = None, timeout: Any = None) -> Any: ...


class IntegrityClient:
    def __init__(self, http: _Http, *, secret: str, base_url: str = "", timeout: float = 2.0):
        self._http, self._secret, self._base, self._timeout = http, secret, base_url.rstrip("/"), timeout

    def _post(self, path: str, body: dict) -> dict | None:
        try:
            r = self._http.post(f"{self._base}/v1/integrity/{path}", json=body, headers={SECRET_HEADER: self._secret},
                                timeout=self._timeout)
        except Exception as exc:  # noqa: BLE001 - any transport failure means M18 is out of reach
            log.warning("M18 unreachable for %s: %s", path, exc)
            return None
        if r.status_code >= 400:
            log.warning("M18 refused %s: %s", path, r.status_code)
            return None
        return r.json()

    def probe_ladder(self, session_id: UUID | str, *, concept: str, depth_0_score: float, depth_2_score: float,
                     depth_0: dict, depth_2: dict, at_turn: int) -> dict | None:
        """M06, once a ladder closes. ``depth_*`` are ``{turn_id, text, t_start_ms, t_end_ms}``."""
        return self._post("probe-ladders", {"session_id": str(session_id), "concept": concept,
                                            "depth_0_score": depth_0_score, "depth_2_score": depth_2_score,
                                            "depth_0": depth_0, "depth_2": depth_2, "at_turn": at_turn})

    def answer_started(self, session_id: UUID | str, turn_id: UUID | str, *, at_ms: int, ttft_ms: int,
                       difficulty: str) -> dict | None:
        """M06, when the student starts answering: how long they took to begin."""
        return self._post("answers", {"session_id": str(session_id), "turn_id": str(turn_id), "at_ms": at_ms,
                                      "ttft_ms": ttft_ms, "difficulty": difficulty})

    def duplicates(self, session_id: UUID | str, turn_id: UUID | str, *, at_ms: int, text: str,
                   references: list[dict]) -> dict | None:
        """M06, with M05's model answers as ``[{id, label, text}]``. Neither text is kept by M18."""
        return self._post("duplicates", {"session_id": str(session_id), "turn_id": str(turn_id), "at_ms": at_ms,
                                         "text": text, "references": references})

    def paste(self, session_id: UUID | str, *, at_ms: int, text: str, scaffold: list[str] | None = None,
              earlier: str = "", turn_id: UUID | str | None = None) -> dict | None:
        """M07, on a paste in the editor. Reply may carry a ``probe`` for M06 to ask about the pasted code."""
        body: dict = {"session_id": str(session_id), "at_ms": at_ms, "text": text, "scaffold": scaffold or [],
                      "earlier": earlier}
        if turn_id:
            body["turn_id"] = str(turn_id)
        return self._post("pastes", body)

    def reprobe_outcome(self, session_id: UUID | str, signal_id: UUID | str, *, explained: bool) -> dict | None:
        """M06, after the re-probe a flag asked for: did the student explain it?"""
        return self._post("reprobes", {"session_id": str(session_id), "signal_id": str(signal_id),
                                       "explained": explained})
