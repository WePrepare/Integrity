# M18 — Integrity, Proctoring & Anti-Impersonation

Evidence, not accusation. Nothing auto-fails. Spec: `plan_in_depth/M18_Integrity.md`; status: `plan_in_depth/M18_Integrity_TODO.md`.
API :8118, web :5218, route noun `integrity`.

```bash
cd Backend && python -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/python -m pytest -q && .venv/bin/python -m ruff check .
```

Run it: start the API, then the screens.

```bash
cd Backend && .venv/bin/python -m uvicorn backend_M18_Integrity.app:app --port 8118
cd Frontend && npm ci && npm run dev
```

Open http://localhost:5218/integrity. The review queue is at `/integrity/review?as=admin` (`?as=student` to go back).
A host module wraps its screen in `IntegritySession` from `Frontend/frontend_M18_Integrity`.
