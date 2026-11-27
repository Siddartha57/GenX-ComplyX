"""FastAPI entry point.  Run from the repo root:
    uvicorn backend.app.main:app --reload --port 8000
"""
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from .api import actions, audit, auth, dashboard, documents, findings, qa, reference, users
from .config import get_settings
from .db import SessionLocal, get_db, init_db


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    init_db()
    from .agents.pipeline import recover_interrupted
    from .services.seed import ensure_demo_users
    db = SessionLocal()
    try:
        ensure_demo_users(db)      # there is always someone who can log in
        recover_interrupted(db)
    finally:
        db.close()
    yield


settings = get_settings()
app = FastAPI(
    title="ComplyX API",
    description="AI Regulatory Change & Compliance Copilot",
    version="1.0.0",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_methods=["*"],
    allow_headers=["*"],
    # let the browser read the pagination total and download filenames
    expose_headers=["X-Total-Count", "Content-Disposition"],
)
for module in (auth, users, reference, documents, findings, actions, dashboard, audit, qa):
    app.include_router(module.router)


@app.get("/health", tags=["system"])
def health(db: Session = Depends(get_db)) -> dict:
    db.execute(text("SELECT 1"))
    return {"status": "ok", "llm_mode": settings.llm_mode, "model": settings.llm_model}
