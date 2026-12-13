# M18 · Integrity, Proctoring and Anti-Impersonation

Evidence, not accusation. Nothing auto-fails.

| | |
|---|---|
| Ports | API 8118 · web 5218 |
| Route | `/v1/integrity` |
| Spec | `plan_in_depth/M18_Integrity.md` |
| Status | `plan_in_depth/M18_Integrity_TODO.md` |

## Run

```bash
cd Backend && python -m uvicorn backend_M18_Integrity.app:app --port 8118
cd Frontend && npm run dev
```

Open http://localhost:5218/integrity. The review queue is at `/integrity/review?as=admin` (`?as=student` to go back).

## Test

```bash
cd Backend && python -m pytest -q
```

## Using it from another module

Wrap the host screen in `IntegritySession` from `Frontend/frontend_M18_Integrity`.
