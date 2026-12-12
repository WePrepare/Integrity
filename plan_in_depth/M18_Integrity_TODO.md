# M18 — TODO · Integrity, Proctoring & Anti-Impersonation

> **Completion: 57.5%** — 8 of 20 requirements are met, 7 partly met, and 5 unstarted. This counts FR-18.4 and FR-18.15 on the local integration branches after browser verification. They are pending merge.
>
> _Method: `(met + ½ × partial) ÷ total`, counted from the spec, 2026-08-28. One measure applied the same way to all nineteen modules so they compare; it counts requirements, not screens or gates._

Task list for taking **M18 — Integrity, Proctoring & Anti-Impersonation** to 100% of [M18_Integrity.md](M18_Integrity.md).

> **This is the branch that holds the plan.** The `todo` branch carries the
> spec and this list and nothing else, so the module's own history stays
> about its code. Sync it here when something lands.

> **Read this first when starting a session on M18.** It is the running state of
> the module: what is done, what is next, and what is deliberately deferred.
> Update it as things land — a stale list is worse than no list, because the
> next session trusts it.

- **Repo:** `Integrity`

Legend: ✅ done · 🟡 partly done · ⬜ not started

---

### 2026-12-12 — audit of the nine partial requirements

| Requirement | What is working and what still needs to ship |
|---|---|
| FR-18.1 Modes | Standalone mode and consent gates work. Self-assessed records are now visible only to the student, including in session lists. Verify mode selection and lifecycle in the host modules. |
| FR-18.3 Recording indicator | The standalone component exists. Mount it throughout a consented proctored session in a host module and verify start, stop and resume. |
| FR-18.4 Probe collapse | M06 submits a completed depth-0/depth-2 ladder when the opening answer is judged correct and the deeper answer is an explicit give-up or a fundamental error. M18 checks the linked interview and accepts only evidence recorded after collection began. |
| FR-18.5 Focus duration | The browser collector and backend work. Attestations now count a retried blur once and use measured focus-return times. Mount and verify the collector in a host. |
| FR-18.6 Paste classification | The M18 service classifies scaffold, internal and external pastes. M07 must pass the pasted text and editor context to M18 and handle the returned follow-up. |
| FR-18.7 Latency | The service uses a difficulty-conditioned personal baseline. M06 must send measured start delays and difficulty. |
| FR-18.9 Near duplicates | The service compares against supplied references. M06 needs an approved reference source from M05 and must submit the answer and references. |
| FR-18.15 Re-probe | M06 asks a separate follow-up in the scheduled turn window and sends its assessed outcome to M18. The service-only `POST /v1/integrity/reprobe-outcomes` records the outcome once and updates the student's Integrity record. The supplemental answer stays out of interview scoring. |
| FR-18.20 Retention/deletion | On-request deletion already voids the live attestation. Automatic expiry awaits an approved retention period, and institutional notification is outstanding. |

The first eight requirements can advance with browser events, text, or existing interview data. The ninth needs a policy decision for signal and evidence expiry. M12 is relevant to the separate visual requirements and raw-media retention.

The M06 and Platform Shell integration branches now mount the mode picker and this module's consent, indicator and focus collector around the interview room. The host session ID scopes the Integrity record. Keep FR-18.1, FR-18.3 and FR-18.5 partial until the three changes land together and a browser session against the running services verifies consent, refresh, focus loss and interview end.

The opt-in M06 cross-service test uses the real M18 HTTP API and checks both a cleared flag and a recorded knowledge gap, with repeat submissions and no M13 evaluation. Set `M18_TEST_BACKEND` to the Integrity `Backend` directory to run `test_integrity_flow.py` from M06. M06 uses `M18_BASE_URL` when M18 is served away from `http://127.0.0.1:8118`.

The local Platform Shell browser test used separate M06 and M18 APIs, disposable databases and a deterministic assessor. After consent, the student answered the depth-0 and depth-1 questions, gave up on depth 2, saw the supplemental follow-up three questions later and submitted it. M18 recorded one issued and one passed re-probe, cleared the flag and returned a clean band. The regular M06 transcript length was unchanged by the supplemental answer.

Also corrected the FR-18.13 band floor: a live low-severity flag now yields at least minor anomalies even when its confidence is below 1.

### 2026-12-08 — the screens

- `Frontend/frontend_M18_Integrity` (:5218): self-check, consent, recording bar, session report with attestation,
  appeal, delete, and the admin review queue. Focus is collected in the browser; absences under 1 s are ignored.
- New route: `GET /v1/integrity/candidates/{candidate_id}/sessions`.
- Design: `docs/superpowers/specs/2026-12-08-integrity-screens-design.md`. The consent screen lists only what is
  watched, not the camera and audio in the spec's mock-up.
- Not done: mounting in Platform_Shell; no module wraps its screen yet; no browser paste detection.

### 2026-12-07 — CI

- `.github/workflows/ci.yml` runs ruff, the tests and the gates on every push to main and every pull request.
  It needs the repository secret `WEPREPARE_READ_TOKEN` (read-only) to fetch Platform_Core.

### 2026-10-05 — from the voice research (M11, Revision 2)

- What M18 can take from Revision 2: browser VAD timestamps and M11's per-turn
  audio (FR-11.19), the inputs to a within-session speaker-consistency check.
- Not covered by the 2026-10-04 sweep, so still this module's own research:
  speaker embeddings, diarisation (M11 §15.5 names pyannote) and face counting
  (the spec names MediaPipe).
- Nothing found changes the spec's exclusion of emotion or stress inference
  from face or voice.

---

## 0. Ideas and scouting

Things worth building that did not come from the spec — usually from reading
somebody else's implementation. **New ideas go at the top of this section.**

The rule we keep arriving at: borrow a **technique**, not a **component**. The
platform's contracts — character offsets, per-fact provenance, permanent
evidence — are more demanding than general-purpose tools assume, so integration
usually costs more than reimplementing the one idea we actually wanted.

_Nothing scouted for this module yet._

---

## 1. Where the module stands

| | |
|---|---|
| Status | **Started** (2026-11-14; screens 2026-12-08, see the note above). Mode gating, signal models with required evidence, bands, probe collapse + re-probe logic, focus-loss, paste and latency-anomaly and near-duplicate signals, the attestation (what can and cannot be asserted), escalation, appeals (file, queue, decide, student view), `m18_` tables and `/v1/integrity` routes: 126 backend tests (28 gates) and ruff pass. **No M06/M07 wiring, no appeal notifications. Appeals are reviewed by `admin` only until §15.5 (who reviews) is decided.** 🟡 below = server half built, nothing run against real sessions. Thresholds are the spec's [chosen] starting values, untuned. |
| Spec | Written, and the source of every row below. |
| Scope | 20 functional requirements (14 of them P0), 12 acceptance metrics (5 release-blocking), 16 edge cases. |

Everything below is ⬜ because nothing is built. That is the honest state and
it is worth writing down rather than leaving three sections saying
_To fill in._ — the point of this list is that the next session can start from
it instead of re-reading a six-hundred-line spec.

---

## 2. Functional requirements

Spec §4, verbatim. This is the authoritative list.

| FR | | Priority |
|---|---|---|
| FR-18.1 | 🟡 Three modes: practice (no telemetry) / self-assessed / proctored | P0 |
| FR-18.2 | ✅ Explicit consent screen before any proctored session | P0 |
| FR-18.3 | 🟡 Persistent recording indicator during proctored sessions: built; no host module uses it yet | P0 |
| FR-18.4 | ✅ Probe-depth collapse as the primary integrity signal, verified in Platform Shell on the integration branches | P0 |
| FR-18.5 | 🟡 Focus/blur events with durations: collected by the browser; no host module uses it yet | P0 |
| FR-18.6 | 🟡 Paste classification: scaffold / internal / external | P0 |
| FR-18.7 | 🟡 Response-latency anomaly vs the student's own baseline: built server side (`latency.py`, `POST /answers`, service only). Low severity at z > 2.5, only slower than their own usual, per difficulty, needs 3 prior sessions and 3 answers; nothing in practice; deleted with the session. M06 does not send start-delays yet; thresholds untuned | P1 |
| FR-18.8 | ⬜ Within-session style-shift detection | P1 |
| FR-18.9 | 🟡 Near-duplicate matching against known model answers: built server side (`neardup.py`, `POST /duplicates`, service only). Exact match on 5-word phrases, flagged at 80% of the answer found in one reference, medium, asks for a walk-through; never stores the answer or the reference. The caller (M06) must send the references; M05 holds the model answers and nothing sends them yet. Thresholds untuned | P1 |
| FR-18.10 | ⬜ Speaker consistency via ECAPA-TDNN within a session | P1 |
| FR-18.11 | ⬜ Multi-face detection | P1 |
| FR-18.12 | ⬜ Sustained reading-gaze detection (distinct from thinking-away) | P2 |
| FR-18.13 | ✅ Graded integrity bands, never a boolean | P0 |
| FR-18.14 | ✅ **No code path from any signal to a score** | P0 |
| FR-18.15 | ✅ Automatic re-probe on a mid-session signal, verified in Platform Shell on the integration branches | P0 |
| FR-18.16 | ✅ Full disclosure of every flag to the student with evidence | P0 |
| FR-18.17 | ✅ Appeal flow with human review | P0 |
| FR-18.18 | ⬜ Quality gating: noisy conditions suppress signals | P0 |
| FR-18.19 | ✅ **No AI-text classifier used as a flag source** | P0 |
| FR-18.20 | 🟡 Signals retained per the retention policy, deletable on request | P0 |

---

## 3. Acceptance gates

Spec §13. A **[GATE]** is release-blocking; the rest are tracked.

| AC | | Target |
|---|---|---|
| AC-18.1 **[GATE]** | ⬜ Code path from any integrity signal to a score | 0 (CI dependency check) |
| AC-18.2 **[GATE]** | ⬜ Flags without evidence | 0 |
| AC-18.3 **[GATE]** | ⬜ Flags not disclosed to the student | 0 |
| AC-18.4 **[GATE]** | ⬜ No AI-text classifier in the flag pipeline | code review + CI grep |
| AC-18.5 **[GATE]** | ⬜ Telemetry collected in practice mode | 0 |
| AC-18.6 | ⬜ False-positive rate on the honest-adverse suite | < 2% |
| AC-18.7 | ⬜ Speaker verification EER | < 5% |
| AC-18.8 | ⬜ Re-probe clears a signal | ≥ 60% of fired signals |
| AC-18.9 | ⬜ Appeals resolved within 2 working days | ≥ 95% |
| AC-18.10 | ⬜ Appeals upheld | tracked; > 40% means thresholds are wrong |
| AC-18.11 | ⬜ Suppression rate per signal | tracked; > 60% means the signal is noise |
| AC-18.12 | ⬜ Students who report feeling surveilled (survey, proctored mode) | < 15% |

---

## 4. Edge cases

Spec §12. Listed in full, because several are one afternoon each and are the
difference between a demo and a product.

| EC | | Expected behaviour |
|---|---|---|
| EC-18.1 | ⬜ Sibling walks behind the student | Multi-face suppressed (< 3 s, frame edge) |
| EC-18.2 | ⬜ Shared room, roommate visible throughout | Multi-face fires; disclosed; student explains in one click; dismissed |
| EC-18.3 | ⬜ Notification popup causes 2-second blur | `info`, never escalates |
| EC-18.4 | ⬜ Student legitimately looks at a second monitor for the JD | Reading-gaze may fire; re-probe clears it |
| EC-18.5 | ⬜ Student has a cold; voice changes mid-session | Speaker check widens thresholds on quality; if it fires, re-probe and human review, never auto-action |
| EC-18.6 | ⬜ Student pastes their own earlier function | Classified `internal`; ignored |
| EC-18.7 | ⬜ Genuinely fast, brilliant student | Baseline is personal; their normal is fast; no anomaly |
| EC-18.8 | ⬜ First-ever session (no baseline) | Latency and style signals suppressed entirely |
| EC-18.9 | 🟡 Bad lighting throughout | All visual signals suppressed; attestation says so in `cannot_assert` |
| EC-18.10 | ⬜ No camera in a proctored session | Allowed if the institution permits; attestation lists the reduced scope |
| EC-18.11 | ⬜ Student appeals and is right | Signal dismissed, band recomputed, reviewer note stored, student notified |
| EC-18.12 | ⬜ Student appeals and is wrong | Dismissal explained specifically; band unchanged; **no additional penalty for appealing** |
| EC-18.13 | ⬜ Placement cell asks for auto-fail | Refused; the reasoning is documented and shared (§15.1) |
| EC-18.14 | ⬜ Signals fire in practice mode | Impossible — collectors aren't instantiated |
| EC-18.15 | 🟡 Student requests deletion of integrity data | Deleted; attestation voided (a deleted session has none); **the cell is not notified yet** |
| EC-18.16 | ⬜ Probe collapse on a student who genuinely memorised from a prep site | Flagged as `medium`, re-probed, and recorded as a *learning* finding — which is the right outcome |

---

## 5. Data model

Spec §5 declares 6 types. None exist.

| Type | | |
|---|---|---|
| `IntegritySignal` | ⬜ | Not written |
| `IntegrityEvidence` | ⬜ | Not written |
| `SessionIntegrity` | ⬜ | Not written |
| `Attestation` | ✅ | `attestation.py`, `GET /v1/integrity/{session_id}/attestation`: built from the collectors the client declared at session open (`collectors`), so nothing is asserted that was not watched; the speaker and camera checks are always on the cannot-assert list because no detector exists here; evidence wording, no score |
| `Appeal` | ⬜ | Not written |
| `BehaviourBaseline` | ⬜ | Not written |

---

## 6. Deferred — inter-module

Not gaps in this module. Each needs a module that is not built or not wired
yet, and each is listed so it is not mistaken for an oversight.

The spec names **M11, M12, M19**. Until those are wired, anything
depending on them is blocked rather than unstarted, and the distinction
matters: one is work waiting to be done and the other is work that cannot
begin.

---

## 7. First moves

When work begins, the order that has worked on M01 and M02:

1. **The manifest and the ports.** `module.json` with `depends_on` declaring
   every upstream as OPTIONAL, each with an `on_missing` sentence a student
   can act on. Rule 2: a missing dependency narrows scope, never quality, and
   never silently.
2. **Identity before endpoints.** Router-level `enforce_access` on
   `ai_core.identity`, so no route can be written without it. A per-route
   check is the one somebody omits on the sixteenth endpoint, and the
   sixteenth endpoint is the one that leaks.
3. **The P0 that carries the module's name**, not the easiest one.
4. **Contract gates from the first commit** — every route has a client, every
   hook has a screen, every response field is declared on the frontend. M01
   shipped ten routes nobody could reach before these existed.
5. **A golden corpus before the third extraction fix**, not after. On M02 it
   found four real bugs within an hour of existing.

