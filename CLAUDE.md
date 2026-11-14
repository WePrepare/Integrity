# M18 Integrity — build guide

Read `plan_in_depth/M18_Integrity.md` first in every session, then `plan_in_depth/M18_Integrity_TODO.md`.

Rules that are tests, not comments:
1. **Evidence, not accusation. Nothing auto-fails.** No code path from any signal to a score (FR-18.14).
2. **Mode gating first.** In `practice` mode no collector is instantiated and nothing is stored (spec 6.1).
3. **Every signal carries non-empty evidence** (spec 5).
4. **No AI-text classifier is a flag source** (FR-18.19). No emotion or stress inference.
5. A missing upstream narrows scope and says so.

One step at a time. Update the TODO, commit, stop and report.
