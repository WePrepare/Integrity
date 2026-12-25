"""M18 — Integrity, on its reserved port 8118 (PORTS.txt)."""
from __future__ import annotations

from contextlib import asynccontextmanager

from ai_core import capacity
from ai_core.dependencies import DependencyStatus
from ai_core.modules_meta import ModuleStatus, module_status
from ai_core.signed_identity import install_from_env
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import config, db
from .dependencies import deps
from .modes import POLICIES
from .router import router

MODULE_ID = "M18"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # With IDENTITY_SECRET set (the shell's), only the shell's signed X-Identity names
    # a caller; X-Role and X-Candidate-Id no longer do (FINDINGS B2). A deployment sets
    # AI_REQUIRE_SIGNED_IDENTITY=1 so a missing secret stops the boot, here, loudly.
    install_from_env()
    capacity.install()  # how many requests can wait at once
    db.init()
    yield


app = FastAPI(title="M18 — Integrity", version="0.1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=config.ORIGINS, allow_methods=["*"], allow_headers=["*"])
app.include_router(router)


@app.get("/health", tags=["meta"])
def health() -> dict:
    return {"status": "ok", "module": MODULE_ID, "modes": sorted(POLICIES)}


@app.get("/v1/deps", response_model=list[DependencyStatus], tags=["meta"])
def dependencies(force: bool = False) -> list[DependencyStatus]:
    """Each upstream, whether it is up, and what is skipped if not. The router's prefix is
    `/v1/integrity`, so this sits here: the System page asks every module for `/v1/deps`."""
    return deps().statuses(force=force)


@app.get("/status", response_model=ModuleStatus, tags=["meta"])
def status() -> ModuleStatus:
    return module_status(MODULE_ID)
