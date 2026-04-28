from __future__ import annotations

import os
import time
from pathlib import Path

from env_bootstrap import load_dotenv_files

# Load `.env` from project dir and parent dir before route imports (clients read os.environ).
load_dotenv_files()

import structlog
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from api.limiter import limiter
from api.routes import eval, feedback, jobs, pdf, scribe, sessions
from db.session import create_db_and_tables

structlog.configure(
    processors=[
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.JSONRenderer(),
    ]
)
logger = structlog.get_logger()

app = FastAPI(
    title="Clinical AI Suite",
    version="1.0.0",
    description="Trial matching (ClinicalTrials.gov, ranking, evidence) and AI medical scribe (SOAP + ICD-10 draft suggestions).",
)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "*").split(","),
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["*"],
)

# ── Routers ───────────────────────────────────────────────────────────────────
app.include_router(jobs.router)
app.include_router(sessions.router)
app.include_router(feedback.router)
app.include_router(eval.router)
app.include_router(pdf.router)
app.include_router(scribe.router)

# ── Static files ──────────────────────────────────────────────────────────────
WEB_DIR = Path(__file__).resolve().parent.parent / "web"
app.mount("/static", StaticFiles(directory=str(WEB_DIR / "static")), name="static")


@app.middleware("http")
async def log_requests(request: Request, call_next):
    t0 = time.monotonic()
    response = await call_next(request)
    ms = round((time.monotonic() - t0) * 1000, 1)
    logger.info("http", method=request.method, path=request.url.path, status=response.status_code, ms=ms)
    return response


@app.on_event("startup")
def on_startup() -> None:
    create_db_and_tables()
    logger.info("startup", version="1.0.0")


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(WEB_DIR / "index.html")


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "version": "1.0.0"}
