"""Profile and nutrition target endpoints."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from .auth import get_current_user
from .database import get_db
from .models import User
from .schemas import (
    NutritionBoundVersionResponse,
    NutritionTargetsUpdate,
    ProfileResponse,
    ProfileUpdate,
)
from .services import (
    get_bound_version_history,
    get_or_create_profile,
    mark_plans_stale,
    require_client,
    serialize_profile,
)

router = APIRouter(prefix="/profile", tags=["Profile"])


@router.get("", response_model=ProfileResponse)
def get_my_full_profile(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return serialize_profile(db, current_user)


@router.put("", response_model=ProfileResponse)
def update_my_profile(
    payload: ProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = get_or_create_profile(db, current_user.id)
    diet_changed = False

    if payload.name is not None:
        cleaned_name = payload.name.strip()
        if len(cleaned_name) < 2:
            raise HTTPException(status_code=422, detail="Name must be at least 2 characters")
        current_user.name = cleaned_name

    if payload.diet is not None and payload.diet != profile.diet:
        profile.diet = payload.diet
        diet_changed = True

    if payload.age is not None:
        profile.age = payload.age
    if payload.height_cm is not None:
        profile.height_cm = payload.height_cm
    if payload.weight_kg is not None:
        profile.weight_kg = payload.weight_kg
    if payload.primary_goal is not None:
        profile.primary_goal = payload.primary_goal.strip() or None
    if payload.emergency_contact is not None:
        profile.emergency_contact = payload.emergency_contact.strip() or None
    if payload.specialty is not None and current_user.role == "trainer":
        profile.specialty = payload.specialty.strip() or None
    if payload.preferences is not None:
        profile.preferences = [p.strip() for p in payload.preferences if p and p.strip()][:100]
    if payload.recent_meal_ids is not None:
        profile.recent_meal_ids = [r.strip() for r in payload.recent_meal_ids if r and r.strip()][:100]

    if diet_changed and current_user.role == "client":
        mark_plans_stale(db, current_user.id, "Diet preference changed; please regenerate and re-review.")

    db.commit()
    return serialize_profile(db, current_user)


@router.put("/targets", response_model=ProfileResponse)
def update_my_targets(
    payload: NutritionTargetsUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # Dynamic nutrition bounds are strictly controlled by the client's assigned trainer.
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail=(
            "Only your assigned trainer can set or update daily nutrition bounds. "
            "Use PUT /trainer/clients/{client_id}/targets as the assigned trainer."
        ),
    )


@router.get("/targets/history", response_model=list[NutritionBoundVersionResponse])
def get_my_targets_history(
    current_user: User = Depends(require_client),
    db: Session = Depends(get_db),
):
    return get_bound_version_history(db, current_user.id)
