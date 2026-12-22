
from fastapi import FastAPI

app = FastAPI(
    title="Allergy-Aware Nutrition Portal",
    description="Backend API for nutrition planning and professional review",
    version="1.0.0"
)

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
 