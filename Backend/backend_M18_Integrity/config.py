import os
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent
PORT = int(os.getenv("BACKEND_PORT", "8118"))
DATABASE_URL = os.getenv("M18_DATABASE_URL", f"sqlite:///{(BACKEND / 'dev.db').as_posix()}")
MODULE_JSON = ROOT / "module.json"
ORIGINS = ["http://localhost:5218", "http://127.0.0.1:5218"]

# Spec 15.3 proposes 180 days for signals and evidence, pending ethics sign-off, so it is a setting and not a constant.
RETENTION_DAYS = int(os.getenv("M18_RETENTION_DAYS", "180"))
