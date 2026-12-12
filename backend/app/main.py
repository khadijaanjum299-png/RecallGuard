"""FastAPI application entry point for RecallGuard."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any, Dict

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import analysis, audio_voice, auth, cases_dashboard, compliance_reports, evidence
from app.core.config import get_settings
from app.db.database import DatabaseUnavailableError, close_db, db_state, init_db
from app.services.ai.groq_client import is_external_ai_ready
from app.services.seed import seed_initial_data


@asynccontextmanager
async def lifespan(app: FastAPI):
    state = await init_db()
    if state.db is not None:
        await seed_initial_data(state.db)
    yield
    await close_db()


settings = get_settings()

app = FastAPI(
    title="RecallGuard API",
    description=(
        "AI-Powered Forensic Interview & Investigation Intelligence Platform. "
        "Preserve Evidence. Understand Testimony. Strengthen Investigations."
    ),
    version=settings.APP_VERSION,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(DatabaseUnavailableError)
async def db_unavailable_handler(request: Request, exc: DatabaseUnavailableError) -> JSONResponse:
    return JSONResponse(
        status_code=503,
        content={
            "detail": f"Database unavailable: {exc}",
            "storage_mode": db_state.mode,
        },
    )


@app.get("/", tags=["Health"])
async def root() -> Dict[str, str]:
    return {
        "application": "RecallGuard",
        "tagline": "Preserve Evidence. Understand Testimony. Strengthen Investigations.",
        "docs": "/docs",
        "health": "/api/health",
    }


@app.get("/api/health", tags=["Health"])
async def health_check() -> Dict[str, Any]:
    ai_ready, ai_msg = is_external_ai_ready()
    return {
        "status": "ok" if db_state.db is not None else "degraded",
        "version": settings.APP_VERSION,
        "app_env": settings.APP_ENV,
        "mongodb_connected": db_state.mongodb_connected,
        "storage_mode": db_state.mode,
        "db_error": db_state.last_error,
        "groq_ready": ai_ready,
        "groq_message": ai_msg,
    }


app.include_router(auth.router)
app.include_router(cases_dashboard.router)
app.include_router(evidence.router)
app.include_router(audio_voice.router)
app.include_router(analysis.router)
app.include_router(compliance_reports.router)
