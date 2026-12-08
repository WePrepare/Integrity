# M18 Integrity Screens Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans, inline. Steps use checkbox syntax.

**Goal:** Consent, recording bar, disclosure, appeal and review screens for M18, with browser focus collection.

**Architecture:** A React workspace package like M10's (`Frontend/frontend_M18_Integrity`, :5218, proxy to :8118).
Collection and session logic are plain TypeScript with their dependencies passed in; screens are thin over them.

**Tech Stack:** FastAPI, React 19, react-router 7, TanStack Query, `@ai/core` v0.43.1, Vite 6, vitest 3.

**Spec:** `docs/superpowers/specs/2026-12-08-integrity-screens-design.md`

## Global Constraints

- Practice mode: no request, no collector, no storage. Proctored: nothing before consent.
- Copy: "window focus only", "No camera, no microphone"; no score, mark, pass/fail or accusing word.
- Reviewer note: at least 20 characters. Appeal statement: 1 to 2000.
- Commits as the user, no attribution lines.

## Review Focus

- React runs effects twice in development: one session must be opened, not two.
- A send that fails while the network is down: the absence is kept and sent with the next one.
- Focus moving into an iframe inside the page is not an absence.
- A refresh mid-session resumes the same session and clock.
- The two outcome words are inverted for the reader: server `upheld` means the student was right.

---

### Task 1: List a student's sessions

**Files:** Modify `Backend/backend_M18_Integrity/{store.py,router.py}`; test `Backend/tests/test_session_list.py`.

**Produces:** `GET /v1/integrity/candidates/{candidate_id}/sessions` ->
`[{session_id, mode, created_at, band, flags}]`, newest first.

- [ ] Tests: lists own sessions newest first with flag count and band; practice never appears; another student gets
      403; listing leaves `disclosed_to_student_at` unset.
- [ ] Watch fail, add `store.sessions_of(db, candidate_id)` and the route, watch pass, ruff, commit.

### Task 2: Package, types, collector, session logic

**Files:** Create `Frontend/{package.json,tsconfig.base.json,package-lock.json}`,
`Frontend/frontend_M18_Integrity/{package.json,vite.config.ts,index.html}`,
`src/{types.ts,collector.ts,session.ts,words.ts,api.ts,vite-env.d.ts}`; tests `src/__tests__/{collector,session}.test.ts`.

**Produces:**
- `startCollector({watched, now, startedAt, send, defer?}) -> {stop(): Promise<boolean>}`; `stop` is false if
  something could not be sent. Events are `{kind: "blur", at_ms, duration_ms}`.
- `startLive({candidateId, mode, consent, pasteWatched?, post, now, store}) -> Promise<Live | null>`,
  `loadLive`, `clearLive`; `Live = {sessionId, startedAt}`.

- [ ] Tests: one absence from blur + hidden + focus; nothing while the document keeps focus; failed send retried with
      the next; stop while away closes the absence. Practice posts nothing; proctored without consent posts nothing;
      concurrent starts post once; a stored session is resumed.
- [ ] Watch fail, implement, watch pass, commit.

### Task 3: Screens

**Files:** Create `src/components/{IntegrityHome,ProctoringConsent,RecordingIndicator,IntegritySession,CheckPage,
SignalCard,AttestationView,RecordPage,ReviewQueue}.tsx`, `src/{routes.tsx,index.ts,standalone.tsx,ui/theme.css}`;
test `src/__tests__/screens.test.tsx`.

**Produces:** `integrityRoutes({preview})`, `m18Routes`, `IntegritySession`.

- [ ] Tests (server-rendered markup): consent names only what is watched; proctored shows consent and not the host's
      content; practice shows only the content; the bar says "Recording"; a flag card shows time, evidence, action and
      outcome, offers appeal only when proctored and not yet appealed; a review item always shows the statement; the
      outcome buttons send the right word; no screen contains "score", "cheat" or "fail".
- [ ] Watch fail, implement, watch pass, typecheck, build, commit.

### Task 4: CI, docs, browser run

**Files:** Modify `.github/workflows/ci.yml`, `README.md`, `plan_in_depth/M18_Integrity_TODO.md`.

- [ ] Add the frontend job (as M10's). Run backend :8118 and web :5218: self-check, and proctored preview through
      consent, flag, appeal and decision. Fix what that finds, test first.
- [ ] Full suites, update the TODO, commit.
