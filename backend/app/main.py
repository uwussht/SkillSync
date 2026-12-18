# -*- coding: utf-8 -*-
"""SkillSync API.

AI only suggests; the methodist approves. Every score is computed in code.
"""
from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import settings
from .db import Base, SessionLocal, engine, upgrade_schema
from .routers import (
    catalog,
    dashboard,
    employer_tests,
    exports,
    forecast,
    gaps,
    stability,
    syllabus,
    teachers,
    vacancies,
    versions,
)
from .seed.loader import seed_all

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("skillsync")

app = FastAPI(
    title="SkillSync API",
    version="0.1.0",
    description=(
        "Update a college syllabus from real employer demand. "
        "The AI only suggests - nothing changes without the methodist's approval."
    ),
)

if settings.cors_origin_list:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

for module in (catalog, syllabus, vacancies, gaps, teachers,
               employer_tests, exports, forecast, dashboard, versions, stability):
    app.include_router(module.router)
app.include_router(vacancies.mentors)
app.include_router(stability.requests_router)


@app.on_event("startup")
def on_startup() -> None:
    Base.metadata.create_all(engine)
    upgrade_schema()
    if not settings.seed_on_startup:
        log.info("SEED_ON_STARTUP=false - no sample data")
        return
    db = SessionLocal()
    try:
        result = seed_all(db)
        log.info("sample data: %s", result)
    finally:
        db.close()


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception) -> JSONResponse:
    log.exception("unhandled error on %s", request.url.path)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal error", "error": type(exc).__name__,
                 "path": request.url.path},
    )


@app.get("/")
def root() -> dict:
    return {
        "name": "SkillSync",
        "demo_mode": settings.demo_mode,
        "docs": "/docs",
        "note": "AI only suggests. Nothing changes without the methodist's approval.",
    }
