from contextlib import asynccontextmanager
import os
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from . import models  # noqa: F401 - ensure all SQLAlchemy models are registered
from .allergies import router as allergies_router
from .auth import router as auth_router
from .bootstrap import bootstrap_trainer_if_configured
from .database import SessionLocal, engine
from .food_logs import router as food_logs_router
from .foods import router as foods_router
from .profile import router as profile_router
from .recommendations import router as recommendations_router
from .security import ACCESS_COOKIE_NAME
from .trainer import router as trainer_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Safe startup initialization:
    # - When `python migrate.py` already ran as part of startCommand, set
    #   SKIP_STARTUP_MIGRATIONS=1 to avoid redundant migration execution.
    # - Otherwise run additive, idempotent Alembic migrations safely before serving traffic.
    if os.getenv("SKIP_STARTUP_DB_INIT") != "1":
        if os.getenv("SKIP_STARTUP_MIGRATIONS") != "1" and os.getenv("SKIP_CREATE_ALL") != "1":
            from pathlib import Path
            import sys
            backend_dir = Path(__file__).resolve().parents[1]
            if str(backend_dir) not in sys.path:
                sys.path.insert(0, str(backend_dir))
            from migrate import run_safe_migrations
            run_safe_migrations(target_engine=engine)
        with SessionLocal() as db:
            bootstrap_trainer_if_configured(db)
    yield


app = FastAPI(
    title="Allergy-Aware Nutrition Portal",
    description="Backend API for allergy-aware nutrition planning, daily food tracking, AI/ML recommendations, and professional review",
    version="1.1.0",
    lifespan=lifespan,
)

raw_origins = os.getenv(
    "FRONTEND_ORIGINS",
    "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173,http://127.0.0.1:4173",
)
allowed_origins = [
    origin.strip().rstrip("/") for origin in raw_origins.split(",") if origin.strip()
]
if "*" in allowed_origins:
    raise RuntimeError("Wildcard origin '*' is not permitted in FRONTEND_ORIGINS.")

allowed_origins_set = set(allowed_origins)

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-CSRF-Token"],
)

_STATE_CHANGING_METHODS = frozenset({"POST", "PUT", "DELETE", "PATCH"})


def _extract_origin(value: str) -> str | None:
    parsed = urlparse(value)
    if not parsed.scheme or not parsed.netloc:
        return None
    return f"{parsed.scheme}://{parsed.netloc}".rstrip("/")


@app.middleware("http")
async def enforce_origin_for_cookie_mutations(request, call_next):
    # Defense-in-depth CSRF check: reject cross-origin state-changing requests carrying auth cookies.
    if (
        request.method.upper() in _STATE_CHANGING_METHODS
        and request.cookies.get(ACCESS_COOKIE_NAME)
    ):
        origin = request.headers.get("origin")
        referer = request.headers.get("referer")
        request_origin = None
        if origin:
            request_origin = origin.strip().rstrip("/")
        elif referer:
            request_origin = _extract_origin(referer.strip())
        if request_origin and request_origin not in allowed_origins_set:
            return JSONResponse(
                status_code=403,
                content={"detail": "Cross-origin request rejected."},
            )
    return await call_next(request)


@app.middleware("http")
async def add_security_headers(request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


app.include_router(auth_router)
app.include_router(profile_router)
app.include_router(allergies_router)
app.include_router(foods_router)
app.include_router(food_logs_router)
app.include_router(recommendations_router)
app.include_router(trainer_router)


@app.get("/")
def home():
    return {
        "message": "Allergy-Aware Nutrition Portal Backend is running!"
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy"
    }


@app.get("/health/ready")
def readiness_check():
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        raise HTTPException(status_code=503, detail="Database unavailable")
    return {
        "status": "ready",
        "database": "connected",
    }
