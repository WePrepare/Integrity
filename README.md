# M18 · Integrity, Proctoring and Anti-Impersonation

Evidence, not accusation. Nothing auto-fails. This copy holds the backend only.

| | |
|---|---|
| Ports | API 8118 · web 5218 |
| Route | `/v1/integrity` |
| Spec | `plan_in_depth/M18_Integrity.md` |
| Status | `plan_in_depth/M18_Integrity_TODO.md` |

## Test

```bash
cd Backend && python -m pytest -q
```

Run it: start the API, then the screens.

```bash
cd Backend && .venv/bin/python -m uvicorn backend_M18_Integrity.app:app --port 8118
cd Frontend && npm ci && npm run dev
```

Open http://localhost:5218/integrity. The review queue is at `/integrity/review?as=admin` (`?as=student` to go back).
A host module wraps its screen in `IntegritySession` from `Frontend/frontend_M18_Integrity`.
