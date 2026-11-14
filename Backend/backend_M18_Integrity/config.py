import os
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent
PORT = int(os.getenv("BACKEND_PORT", "8118"))
DATABASE_URL = os.getenv("M18_DATABASE_URL", f"sqlite:///{(BACKEND / 'dev.db').as_posix()}")
MODULE_JSON = ROOT / "module.json"
ORIGINS = ["http://localhost:5218", "http://127.0.0.1:5218"]
