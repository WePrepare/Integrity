# M18 Integrity: the screens — design

Date: 2026-12-08. Spec this serves: `plan_in_depth/M18_Integrity.md` (sections 2, 6.9, 8).

## Why

The server half exists, but a student cannot give consent, see what was flagged or contest it, and a reviewer has
nowhere to decide. After this change the module can be used and demonstrated on its own.

## Goals

1. A student can run a **self-check**: start it, switch tabs, end it, and read exactly what was noticed.
2. A proctored session shows consent first, a "Recording" bar throughout, full disclosure after, and an appeal on
   each flag.
3. A reviewer (admin) sees pending appeals with the flag, its evidence and the student's statement, and decides.
4. Another module can wrap its own screen in one component to get consent, the bar and focus collection.

Moves FR-18.2, 18.3, 18.5, 18.16, 18.17 and the visible half of 18.20.

## Not in this change

- Camera, microphone, face, voice, gaze or typing checks.
- Paste detection in the browser (the code editor reports pastes to the server; wiring it is Live Coding's work).
- Mounting in Platform_Shell (a separate PR in that repo).
- The internal health dashboard, notifications, quality gating, closing a flag by follow-up question.

## Must never happen

- A collector running in practice mode, or before consent in a proctored session.
- A screen that claims to record something it does not.
- A score, mark or pass/fail anywhere on these screens. Accusing words ("cheating", "you left the test").
- A reviewer seeing a flag without the student's statement beside it.

## Honest copy (differs from the spec's mock-up)

The spec's consent screen lists camera, audio and typing patterns. Nothing in this build records them, so the screen
lists only what is watched: **whether this window stays in front**, and, where the host module has a code editor,
**pasted code**. It says "no camera, no microphone". The bar keeps the spec's red dot and the word "Recording",
followed by "window focus only".

## Approaches

| | Trade-off |
|---|---|
| **A. The module's own React package, like the other modules (chosen)** | Runs alone on :5218; the shell can mount it later; matches the existing CI shape |
| B. Build the screens inside Platform_Shell | Visible there sooner, but the module cannot run or be tested alone |
| C. Pages rendered by the backend | No second toolchain, but the shell cannot reuse them and the collector needs JavaScript anyway |

## Screens

| Route | What it is |
|---|---|
| `/integrity` | The student's past sessions, and "Start a self-check" |
| `/integrity/check` | The self-check: a plain page that watches focus until "End and see report" |
| `/integrity/sessions/:id` | Disclosure: one card per flag (what, when, evidence, what was done, outcome), appeal on proctored flags, the attestation for proctored sessions, and "Delete this record" with a confirm step |
| `/integrity/review` | Appeal queue, oldest first, overdue marked; decide with a note of at least 20 characters |

```
 ● Recording — window focus only. No camera, no microphone.
 ─────────────────────────────────────────────────────────
 A note about this session                     Proctored
 ┌──────────────────────────────────────────────────────┐
 │ 02:14  This window was not in front for 22 seconds.  │
 │ What we did: noted. Nothing was decided by software. │
 │                       [ Does this look wrong? ]      │
 └──────────────────────────────────────────────────────┘
 What we can say / What we cannot say
```

## Pieces

- `collector.ts`: turns the window's blur, focus and visibility changes into events with durations. One absence is
  one event. A failed send is kept and sent with the next. No React, no DOM globals: they are passed in.
- `IntegritySession`: the wrapper a host module uses (`candidateId`, `mode`, `children`). Practice renders the
  children and does nothing else. Proctored shows `ProctoringConsent` first. A page refresh resumes the same session.
- `RecordingIndicator`, `SignalCard`, `AppealDialog`, `AttestationView`, `ReviewQueue`.
- `api.ts`: one hook per route, and no hook without one.

## Backend change

One new route: `GET /v1/integrity/candidates/{candidate_id}/sessions` returns the student's own sessions (id, mode,
date, band, number of flags). Without it there is no way to find a past session. Listing does not count as disclosure;
opening a record does, as now.

## My calls, to check

- Inside the platform a student can start only a self-check. A proctored session is started by the host module. The
  standalone app on :5218 adds a "proctored preview" button so consent, appeal and review can be shown.
- Absences are timed in the browser. One that ends by closing the tab is not reported.
- The review screen shows "for staff only" to anyone the server refuses; the server stays the real check.

## Done when

Backend tests, gates and ruff pass; frontend tests, typecheck and build pass and run in CI; the self-check and the
proctored preview through to a decided appeal work in a browser; the TODO is updated.
