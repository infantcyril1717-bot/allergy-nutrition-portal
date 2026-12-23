from contextlib import asynccontextmanager
import os

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from . import models  # noqa: F401 - ensure all SQLAlchemy models are registered
from .allergies import router as allergies_router
from .auth import router as auth_router
from .database import Base, engine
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
allowed_origins = [origin.strip() for origin in raw_origins.split(",") if origin.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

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
