# M18 — Integrity, Proctoring & Anti-Impersonation

> **Master plan reference:** §44 · **Phase:** 3 · **Owner:** E2 · **Depends on:** M6, M7, M11, M12 · **Feeds:** M19
> **Design principle, absolute: evidence, not accusation. Nothing auto-fails.**

---

## 1. In one paragraph

It is an assessment product used by an institution, so integrity is not optional — but the way most proctoring systems work (flag, accuse, auto-fail, no appeal) is both unjust and, at our scale, unnecessary. Our primary anti-cheat is not surveillance at all: it is the **probe ladder**. A copied or AI-generated answer is fluent at depth 0 and collapses at depth 2, because the student cannot explain the mechanism behind words they didn't produce. Everything else — focus loss, paste events, latency anomalies, speaker verification, multi-face detection — is *supporting* evidence that routes a turn to a live re-probe or a human review, never to a verdict. Every flag is evidence-linked, visible to the student, severity-graded, and appealable.

---

## 2. Reverse-thinking: the user

### 2.1 The three students affected

| Student | Reality | What bad proctoring does | What ours does |
|---|---|---|---|
| **Honest, anxious** | Looks away to think, has a sibling walk past | Flags them, they panic, performance collapses | Nothing visible; signals stay below threshold |
| **Honest, bad setup** | Shared room, one laptop, patchy wifi | Flags everything, fails them | Quality gating suppresses noisy signals |
| **Actually cheating** | Second screen with ChatGPT | Might catch it, might not | Collapses at probe depth 2 — the content betrays them, not the camera |

**The honest anxious student is who the design optimises for.** A false accusation costs a real student real harm; a missed cheat in a *practice* product costs almost nothing. The precision/recall trade-off is therefore deliberately, explicitly asymmetric.

### 2.2 What the student sees and when

**Practice mode:** nothing. No telemetry, no camera requirement, no integrity anything. The overwhelming majority of usage is here and it should feel like a private rehearsal room.

**Self-assessed mode:** telemetry on, results shown *only to the student*:
```
  Session integrity: clean
  ⓘ I noticed you switched tabs twice (0:42, 8:15). In a real
    proctored drive that gets flagged. Just so you know.
```
Framed as *preparation for a real proctored test*, which is genuinely useful information and completely non-threatening.

**Proctored mode (institution-run):** a clear consent screen before, a persistent indicator during, and full disclosure after.

```
┌───────────────────────────────────────────────────────────────┐
│  This session is proctored                                    │
│                                                               │
│  Your placement cell has asked for this one to be monitored.  │
│                                                               │
│  What's recorded:  camera, screen focus, paste events,        │
│                    typing patterns, audio                     │
│  What's checked:   that it's you, that you're working alone,  │
│                    and that answers are your own              │
│  What happens:     anything unusual is shown to you with the  │
│                    evidence, and you can contest it.          │
│                    Nothing is decided automatically.          │
│                                                               │
│  Who sees it:      you, and your placement cell               │
│                                                               │
│  [ I understand — start ]        [ Not now ]                  │
└───────────────────────────────────────────────────────────────┘
```

### 2.3 When something is flagged

```
  A note about this session

  At 14:20 there was a 22-second gap where the window wasn't
  focused, and your next answer arrived unusually fast and in
  a different style from the rest of your session.

  ┌─────────────────────────────────────────────────────────┐
  │ 14:20  window lost focus (22s)                      ▶    │
  │ 14:42  answer began, 0.4s after focus returned           │
  │ 14:42  "The time complexity is O(n log n) due to the     │
  │        divide-and-conquer recursion depth of log n..."   │
  │        ← style differs from your other 11 answers        │
  └─────────────────────────────────────────────────────────┘

  I re-asked a related question at 16:05 to check. You answered
  it well, so this is noted but not concerning.

  Does this look wrong to you?   [ Yes, let me explain ]
```

**Note the structure:** what we saw, when, the evidence, **what we did about it** (the re-probe), and the outcome. The student is never left guessing, and a re-probe that goes well *closes* the flag rather than leaving a permanent mark.

### 2.4 The re-probe (the humane and effective mechanism)

When a signal fires mid-session, we don't stop the interview or show a warning. The interviewer simply asks a fresh variant of the same concept a few minutes later, in the natural flow of the round:

> *"Actually, going back to complexity — if the recursion only split into three parts instead of two, what changes?"*

- Answers it well → the flag downgrades to `noted`, no further action.
- Cannot answer at all → the flag stands, plus the far more useful finding that they don't understand the concept.

**This is better than surveillance in every way**: it's invisible, it's unfakeable, it produces useful pedagogical data, and it can't false-positive on a sibling walking past.

---

## 3. Reverse-thinking: the developer

### 3.1 The seven traps

**Trap 1 — Building a surveillance product.** Gaze tracking + face detection + screen recording feels thorough and is mostly theatre: high false positives, real harm, and easily defeated by a phone off-camera. *Counter: content-based detection (probe depth) is primary; telemetry is corroborating only, and no single signal can produce a conclusion (§6.2).*

**Trap 2 — Auto-failing on a threshold.** *Counter: architecturally impossible — there is no code path from a signal to a score change. Flags route to `re_probe`, `note`, or `human_review`. This is enforced by the type system: `IntegritySignal` has no field that any scoring module reads.*

**Trap 3 — Treating AI-text detectors as reliable.** Perplexity-based detectors (DetectGPT, GPTZero, Binoculars) have well-documented false-positive rates, especially on non-native English writers — which is most of our users. Using one as evidence against a student would be indefensible. *Counter: we do not ship an AI-text classifier as a flag source. We use near-duplicate matching against known model answers (a factual claim, not a probabilistic one) and, primarily, the probe ladder (§6.4).*

**Trap 4 — Paste detection without context.** Students paste their own earlier code, the provided scaffold, or a signature we gave them. *Counter: three-way classification, and only `external` counts (§6.5).*

**Trap 5 — Speaker verification that fails on a bad mic.** Voice embeddings shift with the microphone, room, and illness. *Counter: enrol per-session (not globally), use a within-session consistency check rather than an identity claim, and widen thresholds when audio quality is poor (§6.6).*

**Trap 6 — No appeal path.** A flag a student cannot contest is a punishment without process. *Counter: the appeal flow is built in Phase 3 alongside the flags, not later.*

**Trap 7 — Telemetry in practice mode.** Collecting keystroke dynamics from a student practising alone at midnight is unnecessary and creepy. *Counter: mode-gated collection; practice mode collects nothing (§6.1).*

### 3.2 The non-obvious hard parts

1. **Base rates are low and precision is everything.** If 2% of sessions involve cheating and our detector has 90% recall and 95% specificity, most flags are still false positives. Design for precision; accept low recall.
2. **Focus-loss events are extremely noisy.** Notifications, alt-tab to check the time, a Teams popup. Duration and *what happened next* matter far more than the count.
3. **Latency anomalies need a personal baseline.** A fast student answering fast is not suspicious. Only a deviation from their own pattern, conditioned on difficulty, means anything.
4. **Style-shift detection is subtle.** Comparing an answer's register to the student's other answers *in the same session* is far more robust than comparing to a population model. Same-session comparison also naturally controls for L1 and education.
5. **The placement cell may want more than we should give them.** They will ask for auto-fail and a ranked cheat list. Have the conversation early, with the reasoning, before the pilot.

---

## 4. Functional requirements

| ID | Requirement | Priority |
|---|---|---|
| FR-18.1 | Three modes: practice (no telemetry) / self-assessed / proctored | P0 |
| FR-18.2 | Explicit consent screen before any proctored session | P0 |
| FR-18.3 | Persistent recording indicator during proctored sessions | P0 |
| FR-18.4 | Probe-depth collapse as the primary integrity signal | P0 |
| FR-18.5 | Focus/blur events with durations | P0 |
| FR-18.6 | Paste classification: scaffold / internal / external | P0 |
| FR-18.7 | Response-latency anomaly vs the student's own baseline | P1 |
| FR-18.8 | Within-session style-shift detection | P1 |
| FR-18.9 | Near-duplicate matching against known model answers | P1 |
| FR-18.10 | Speaker consistency via ECAPA-TDNN within a session | P1 |
| FR-18.11 | Multi-face detection | P1 |
| FR-18.12 | Sustained reading-gaze detection (distinct from thinking-away) | P2 |
| FR-18.13 | Graded integrity bands, never a boolean | P0 |
| FR-18.14 | **No code path from any signal to a score** | P0 |
| FR-18.15 | Automatic re-probe on a mid-session signal | P0 |
| FR-18.16 | Full disclosure of every flag to the student with evidence | P0 |
| FR-18.17 | Appeal flow with human review | P0 |
| FR-18.18 | Quality gating: noisy conditions suppress signals | P0 |
| FR-18.19 | **No AI-text classifier used as a flag source** | P0 |
| FR-18.20 | Signals retained per the retention policy, deletable on request | P0 |

---

## 5. Data contracts

```python
class IntegritySignal(BaseModel):
    id: UUID
    session_id: UUID
    turn_id: UUID | None
    kind: Literal["probe_collapse","focus_loss","external_paste","latency_anomaly",
                  "style_shift","near_duplicate","speaker_mismatch","multi_face",
                  "reading_gaze","face_absent"]
    at_ms: int
    duration_ms: int | None
    severity: Literal["info","low","medium","high"]
    confidence: float
    evidence: list[IntegrityEvidence]     # REQUIRED, non-empty
    quality_gated: bool                   # was it suppressed for noise?
    action_taken: Literal["none","noted","re_probe_scheduled","human_review"]
    resolution: Literal["open","cleared_by_reprobe","upheld","dismissed",
                        "appealed"] | None
    # DELIBERATELY ABSENT: any field a scoring module reads (FR-18.14)

class IntegrityEvidence(BaseModel):
    kind: Literal["event_log","transcript_span","audio_clip","frame_hash",
                  "keystroke_window","code_diff"]
    t_start_ms: int; t_end_ms: int
    description: str                      # student-readable
    artifact_uri: str | None

class SessionIntegrity(BaseModel):
    session_id: UUID
    mode: Literal["practice","self_assessed","proctored"]
    signals: list[IntegritySignal]
    band: Literal["clean","minor_anomalies","review_recommended","strong_anomalies"]
    reprobes_issued: int
    reprobes_passed: int
    disclosed_to_student_at: datetime | None
    attestation: Attestation | None

class Attestation(BaseModel):
    """Only produced for proctored sessions. What we can and cannot assert."""
    session_id: UUID
    can_assert: list[str]      # "single speaker throughout", "no external paste"
    cannot_assert: list[str]   # "off-camera assistance", "second device"
    band: str
    issued_at: datetime
    # Honesty about limits is what makes the attestation worth anything

class Appeal(BaseModel):
    id: UUID
    signal_ids: list[UUID]
    candidate_id: UUID
    statement: str
    submitted_at: datetime
    status: Literal["pending","upheld","dismissed"]
    reviewer_id: str | None
    reviewer_note: str | None
    resolved_at: datetime | None

class BehaviourBaseline(BaseModel):
    """Personal baselines — the only fair reference for anomaly detection."""
    candidate_id: UUID
    ttft_by_difficulty: dict[str, tuple[float, float]]   # mean, sd
    typing_wpm_mean: float; typing_wpm_sd: float
    keystroke_iki_distribution: list[float]
    answer_length_mean: float
    register_embedding: list[float]        # their typical style
    n_sessions: int
```

---

## 6. The pipeline in minute detail

### 6.1 Mode gating (the first and most important rule)

```
practice        : NO telemetry collected. No camera required. No signals stored.
self_assessed   : telemetry on; signals visible ONLY to the student;
                  no attestation; not shared with the institution
proctored       : full signal set; consent required; attestation produced;
                  shared with the placement cell
```
Enforced at the collection layer — in practice mode the client-side collectors are not even instantiated, so there is no data to leak.

### 6.2 The primary signal: probe collapse

```python
def detect_probe_collapse(ladder: ProbeLadderState, turn) -> Signal | None:
    """
    A copied/generated answer is FLUENT at depth 0 and EMPTY at depth 2.
    An honest partially-knowledgeable answer degrades gradually.
    """
    if ladder.depth_0_score >= 3.5 and ladder.depth_2_score <= 1.0:
        gap = ladder.depth_0_score - ladder.depth_2_score
        return Signal(kind="probe_collapse", severity="medium",
                      confidence=min(0.8, gap / 4),
                      evidence=[quote(depth_0), quote(depth_2)])
    return None
```

**This is the highest-precision signal we have**, because it measures the thing that actually matters: does the student understand what they said? It cannot be defeated by hiding a phone, and it produces useful pedagogical information whether or not cheating occurred.

**Important calibration point:** a high depth-0 / low depth-2 pattern is *also* what a student who memorised an answer from a prep site looks like — and honestly, that's worth flagging too, but as a *learning* finding rather than an integrity one. Severity stays `medium` and the action is always a re-probe first.

### 6.3 Telemetry signals

| Signal | Detection | Severity | Notes |
|---|---|---|---|
| `focus_loss` | `visibilitychange` / `blur`, with duration | `info` < 5 s · `low` 5–20 s · `medium` > 20 s | Only `medium` combined with another signal escalates |
| `external_paste` | Editor paste, classified (§6.5) | `medium` | Triggers a re-probe on that code |
| `latency_anomaly` | z-score of TTFT vs personal baseline, conditioned on difficulty | `low` at z > 2.5 | Needs ≥ 3 prior sessions or it's suppressed |
| `style_shift` | Answer register vs the student's other answers **in the same session** | `low`–`medium` | Same-session comparison controls for L1 |
| `near_duplicate` | MinHash against known model answers + public solutions | `medium` | A factual match, not a probabilistic guess |
| `speaker_mismatch` | ECAPA-TDNN cosine vs session enrolment | `high` | Quality-gated hard |
| `multi_face` | MediaPipe face count > 1 for > 3 s | `medium` | Extremely common false positive in shared rooms — see gating |
| `reading_gaze` | Stable off-axis gaze > 2.5 s **during speech** | `low` | Corroborating only, never alone |
| `face_absent` | No face > 10 s while speaking | `low` | Often just a laptop angle |

**No single signal above `low` produces any action other than a re-probe.** Escalation to `human_review` requires **two independent signal kinds at `medium`+ in the same session**, or one `high` (speaker mismatch) with good audio quality.

### 6.4 What we deliberately do NOT do

```
✗ AI-generated-text classifiers (DetectGPT / GPTZero / Binoculars style)
    Reason: documented high false-positive rates on non-native English writers,
    which is most of our users. Using one against a student is indefensible.
    We use exact/near-duplicate matching (a factual claim) and probe depth instead.

✗ Screen recording / screenshot capture
    Reason: enormous privacy cost, easily defeated by a second device,
    and it would require a browser extension we don't want to ask for.

✗ Browser lockdown / kiosk mode
    Reason: hostile, breaks accessibility tools, and defeated by a phone.

✗ Emotion or stress inference from face or voice as an integrity signal
    Reason: contested science, and "looked nervous" is not evidence of anything.
    (Also forbidden platform-wide by M12.)

✗ Continuous identity verification against a stored photo ID
    Reason: face-verification bias is well documented; within-session voice
    consistency achieves the actual goal (nobody swapped mid-test) without it.
```

**This list goes in the thesis and in the placement-cell conversation.** What we refuse to build is a design contribution.

### 6.5 Paste classification
```
size < 40 chars                                       → ignore
exact match to provided scaffold/signature            → "scaffold", ignore
substring of text earlier in this buffer/session      → "internal", ignore
otherwise                                             → "external"
```
`external` triggers a probe on the pasted region — *"walk me through line 7"* — which is both the check and a genuinely good interview question.

### 6.6 Speaker consistency
```
enrol: first 8 seconds of confirmed candidate speech in THIS session
       (not a global voiceprint — no cross-session biometric store)
check: rolling cosine similarity of 3-second windows against the enrolment
gate:  suppress entirely if SNR < 12 dB, or if diarisation is uncertain,
       or if the student has declared a condition affecting voice
flag:  sustained similarity below threshold for > 6 s → "high" severity
```
**Session-scoped enrolment is a deliberate privacy choice**: we answer "did the same person speak throughout?" without ever storing a biometric identifier that could be used to identify them later.

### 6.7 Quality gating [prevents most false positives]
```
multi_face      : suppressed if lighting quality poor, or the second face is
                  present for < 3 s, or it appears at the frame edge
                  (a person walking past ≠ a collaborator)
speaker_mismatch: suppressed if SNR < 12 dB or the mic changed mid-session
reading_gaze    : suppressed without gaze calibration
latency_anomaly : suppressed with < 3 prior sessions (no baseline)
style_shift     : suppressed if the session has < 6 answers (nothing to compare)
focus_loss      : never escalates alone
```
Every suppression is recorded with its reason. **Suppression rate is a health metric**: if we're suppressing 60% of a signal, that signal is mostly noise and should be reconsidered.

### 6.8 The re-probe mechanism
```
signal fires at turn N
  → schedule a variant question on the same concept for turn N+2..N+4
    (not immediately — that telegraphs the check)
  → the interviewer asks it naturally, in flow, with no indication
  → outcome:
      answered well      → signal.resolution = "cleared_by_reprobe"
                           severity drops to "info"
      answered poorly    → signal stands; the finding is also recorded as a
                           genuine knowledge gap (which is useful either way)
```

### 6.9 Bands, disclosure, and appeal
```
band = "clean"                if no signal above "info"
       "minor_anomalies"      if signals present but all cleared or low
       "review_recommended"   if ≥2 independent medium+ signals uncleared
       "strong_anomalies"     if a high signal uncleared, or ≥3 medium

disclosure: ALWAYS to the student, with full evidence, before or at the same
            time as any institutional sharing. Never a report the student
            can't see.
appeal:     one click from the disclosure; free text; human review within
            2 working days; outcome shown with the reviewer's note
```

### 6.10 The attestation (and its honest limits)
```json
{
  "can_assert": [
    "A single speaker was present throughout the session",
    "No external content was pasted into the editor",
    "The window remained focused for 97% of the session",
    "Answers survived depth-2 probing on 11 of 12 questions"
  ],
  "cannot_assert": [
    "Whether a second person was present off-camera",
    "Whether a second device was in use",
    "Whether the candidate had prior knowledge of these specific questions"
  ],
  "band": "clean"
}
```
**The `cannot_assert` list is what makes this credible.** A proctoring claim without stated limits is marketing; one with them is evidence. Recruiters and placement cells will trust the second far more once they've been burned by the first.

---

## 7. API surface

```
POST /v1/integrity/{session_id}/telemetry     batched client events (mode-gated)
GET  /v1/integrity/{session_id}               SessionIntegrity (student view)
GET  /v1/integrity/{session_id}/attestation   proctored only
POST /v1/integrity/signals/{id}/appeal
GET  /v1/integrity/appeals/queue              reviewer
POST /v1/integrity/appeals/{id}/resolve
GET  /v1/integrity/health                     signal firing + suppression rates
GET  /v1/candidates/{id}/behaviour-baseline   internal
DELETE /v1/integrity/{session_id}             deletion request
```

**API guarantee:** no scoring service subscribes to any integrity endpoint, and there is no field on `TurnEvaluation` or `Mastery` sourced from an integrity signal. A CI dependency check enforces this.

---

## 8. UI specification

**Components:** `ProctoringConsent` · `RecordingIndicator` (persistent, unmissable) · `IntegrityDisclosure` · `SignalCard` (with evidence playback) · `AppealDialog` · `AttestationView` · `ReviewQueue` (staff) · `IntegrityHealthDashboard` (internal)

**Rules:**
- The recording indicator is **always visible** during a proctored session — top bar, red dot, the word "Recording". Never a subtle icon.
- Every signal shown to the student includes: what, when, the evidence (playable), what we did about it, and the outcome.
- **No integrity information appears anywhere near a score.** Separate section, separate visual language, ideally a separate page.
- Appeal is one tap from any flag.
- Copy is neutral throughout: *"a 22-second gap where the window wasn't focused"*, never *"you left the test"*.

**Staff view (placement cell):** shows the band and the signals with evidence — **and the student's appeal status**. It must be impossible for a reviewer to see a flag without also seeing whether the student contested it.

**Accessibility:** the recording indicator has a text equivalent and is announced; evidence clips have transcripts; the appeal flow is fully keyboard-accessible.

---

## 9. Edge cases

| ID | Case | Behaviour |
|---|---|---|
| EC-18.1 | Sibling walks behind the student | Multi-face suppressed (< 3 s, frame edge) |
| EC-18.2 | Shared room, roommate visible throughout | Multi-face fires; disclosed; student explains in one click; dismissed |
| EC-18.3 | Notification popup causes 2-second blur | `info`, never escalates |
| EC-18.4 | Student legitimately looks at a second monitor for the JD | Reading-gaze may fire; re-probe clears it |
| EC-18.5 | Student has a cold; voice changes mid-session | Speaker check widens thresholds on quality; if it fires, re-probe and human review, never auto-action |
| EC-18.6 | Student pastes their own earlier function | Classified `internal`; ignored |
| EC-18.7 | Genuinely fast, brilliant student | Baseline is personal; their normal is fast; no anomaly |
| EC-18.8 | First-ever session (no baseline) | Latency and style signals suppressed entirely |
| EC-18.9 | Bad lighting throughout | All visual signals suppressed; attestation says so in `cannot_assert` |
| EC-18.10 | No camera in a proctored session | Allowed if the institution permits; attestation lists the reduced scope |
| EC-18.11 | Student appeals and is right | Signal dismissed, band recomputed, reviewer note stored, student notified |
| EC-18.12 | Student appeals and is wrong | Dismissal explained specifically; band unchanged; **no additional penalty for appealing** |
| EC-18.13 | Placement cell asks for auto-fail | Refused; the reasoning is documented and shared (§15.1) |
| EC-18.14 | Signals fire in practice mode | Impossible — collectors aren't instantiated |
| EC-18.15 | Student requests deletion of integrity data | Deleted; attestation voided; cell notified that it was voided |
| EC-18.16 | Probe collapse on a student who genuinely memorised from a prep site | Flagged as `medium`, re-probed, and recorded as a *learning* finding — which is the right outcome |

---

## 10. Failure modes & fallbacks

| Failure | Fallback | Effect |
|---|---|---|
| Telemetry POST fails | Buffer locally, retry, beacon on unload | Partial signal set; attestation notes reduced coverage |
| Speaker verification model unavailable | Signal skipped | `cannot_assert` grows |
| Face detection unavailable | Visual signals skipped | `cannot_assert` grows |
| Re-probe scheduling fails | Signal remains open → human review | Slightly more review load |
| Whole integrity pipeline down | Session proceeds normally; band = `not_assessed` | **The interview never blocks on integrity** |

**The last row is a rule:** integrity infrastructure failing must never prevent a student from completing an interview.

---

## 11. Performance & cost budget

| Operation | Cost |
|---|---|
| Telemetry collection + ingest | negligible |
| Speaker verification (ECAPA, self-hosted) | compute only |
| Face count (client-side, already running for M12) | 0 |
| Near-duplicate matching (MinHash) | negligible |
| Style-shift (embeddings, self-hosted) | negligible |
| Probe-collapse detection | 0 (derived from existing scores) |
| **Per proctored session** | **≈ ₹0** |

Deliberately cheap, because integrity should not be a reason to make sessions expensive.

---

## 12. Test plan

**Unit** — probe-collapse detection on synthetic ladders · paste classification on 30 cases · quality gating on each signal · band computation · **the architectural test: no import path from `integrity` to any scoring module, and no scoring module reads an integrity field** (dependency graph check in CI).

**False-positive suite [the most important tests here]** — 30 recorded honest sessions under adverse conditions: shared room, poor lighting, notification popups, a person walking past, a student who thinks with their eyes closed, a student with an unusual speech pattern, laptop on a lap. **Target: < 2% of these produce a `review_recommended` or worse band.**

**True-positive suite** — 15 sessions with scripted assistance (a second person answering, ChatGPT on a phone, pasted solutions). Measure recall. **We expect this to be modest (maybe 50–70%) and that is acceptable** — precision is what we optimise, and probe collapse catches most content-level assistance regardless of the delivery method.

**Speaker verification** — EER measured on our own recordings across mic types and room conditions. Target EER < 5%, with thresholds set for high precision.

**Appeal flow** — end-to-end: flag → disclosure → appeal → review → resolution → band recomputation → notification.

**Manual QA** (10 min): run a proctored session → alt-tab deliberately → paste external code → confirm the re-probe fires naturally and isn't obvious → check the disclosure shows everything with evidence → appeal a flag → confirm resolution updates the band.

---

## 13. Metrics & acceptance gates

| ID | Metric | Target |
|---|---|---|
| AC-18.1 **[GATE]** | Code path from any integrity signal to a score | 0 (CI dependency check) |
| AC-18.2 **[GATE]** | Flags without evidence | 0 |
| AC-18.3 **[GATE]** | Flags not disclosed to the student | 0 |
| AC-18.4 **[GATE]** | No AI-text classifier in the flag pipeline | code review + CI grep |
| AC-18.5 **[GATE]** | Telemetry collected in practice mode | 0 |
| AC-18.6 | False-positive rate on the honest-adverse suite | < 2% |
| AC-18.7 | Speaker verification EER | < 5% |
| AC-18.8 | Re-probe clears a signal | ≥ 60% of fired signals |
| AC-18.9 | Appeals resolved within 2 working days | ≥ 95% |
| AC-18.10 | Appeals upheld | tracked; > 40% means thresholds are wrong |
| AC-18.11 | Suppression rate per signal | tracked; > 60% means the signal is noise |
| AC-18.12 | Students who report feeling surveilled (survey, proctored mode) | < 15% |

---

## 14. Build order

| Day | Task |
|---|---|
| 1 | Mode gating + collector instantiation rules + practice-mode zero-collection test |
| 2 | Signal schema, evidence requirement, band computation |
| 3 | **Architectural separation test** (CI dependency check) |
| 4 | Probe-collapse detector (from existing ladder data) |
| 5 | Re-probe scheduling + natural insertion into the round |
| 6 | Focus/blur + paste classification (reuses M7 trace) |
| 7 | Personal behaviour baselines |
| 8 | Latency anomaly + style shift (same-session) |
| 9 | Near-duplicate matching against model answers |
| 10 | Speaker consistency (ECAPA, session-scoped enrolment) |
| 11 | Multi-face + reading-gaze (from M12 vectors) + quality gating |
| 12 | Consent screen, recording indicator, disclosure UI |
| 13 | Appeal flow + review queue + resolution |
| 14 | Attestation with `cannot_assert`, false-positive suite, health dashboard |

---

## 15. Open decisions

1. **The placement cell will ask for auto-fail and a ranked list.** They will. Prepare the answer now: *"We can tell you which sessions to look at and why, with evidence, and the student has already seen it and had a chance to respond. We won't produce a verdict, because our false-positive rate on honest students in shared rooms is not low enough for a verdict to be fair — and neither is anyone else's."* Have this conversation in Month 8, with data from the false-positive suite in hand.
2. **Should self-assessed mode be the default for all non-practice sessions?** It gives students useful preparation for real proctoring with zero institutional exposure. Recommendation: **yes**, with proctored reserved for cell-run assessments.
3. **Retention of integrity artifacts.** Proposal: signals and evidence for 180 days, raw media per the M12/M48 policy, deletable on request with the attestation voided. Needs ethics sign-off.
4. **Do we ever share an attestation with a recruiter?** Year-2 question. If we do, the `cannot_assert` list must be included verbatim and non-collapsible — the honest limits are the product.
5. **Who reviews appeals?** Proposal: E1 or E2 in Phase 3 (volume will be tiny), transitioning to a designated placement-cell staff member in the pilot, with our team as an escalation path. Decide before the first proctored session.
