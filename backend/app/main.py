from contextlib import asynccontextmanager
import os

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from . import models  # noqa: F401 - ensure all SQLAlchemy models are registered
from .allergies import router as allergies_router
from .auth import router as auth_router
from .bootstrap import bootstrap_trainer_if_configured
from .database import Base, SessionLocal, engine
from .food_logs import router as food_logs_router
from .foods import router as foods_router
from .profile import router as profile_router
from .recommendations import router as recommendations_router
from .trainer import router as trainer_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Creates any missing tables without modifying or dropping existing tables/records.
    if os.getenv("SKIP_STARTUP_DB_INIT") != "1":
        Base.metadata.create_all(bind=engine)
        with SessionLocal() as db:
            bootstrap_trainer_if_configured(db)
    yield


app = FastAPI(
    title="Allergy-Aware Nutrition Portal",
    description="Backend API for allergy-aware nutrition planning, daily food tracking, AI/ML recommendations, and professional review",
    version="1.0.0",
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

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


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
