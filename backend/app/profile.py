"""Profile, nutrition target history, audit log, data export, and safe deletion endpoints."""
from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .auth import clear_auth_cookies, get_current_user
from .database import get_db
from .models import (
    Allergy,
    FoodLog,
    MealPlan,
    PortalAuditEvent,
    ReviewAudit,
    User,
)
from .schemas import (
    DeleteAccountRequest,
    NutritionBoundVersionResponse,
    NutritionTargetsUpdate,
    PortalAuditEventResponse,
    ProfileResponse,
    ProfileUpdate,
)
from .security import verify_password
from .services import (
    add_portal_audit,
    get_bound_version_history,
    get_or_create_profile,
    mark_plans_stale,
    require_client,
    serialize_food_log,
    serialize_meal_plan,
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
    changed_material_fields: list[str] = []

    if payload.name is not None:
        cleaned_name = payload.name.strip()
        if len(cleaned_name) < 2:
            raise HTTPException(status_code=422, detail="Name must be at least 2 characters")
        current_user.name = cleaned_name

    if payload.diet is not None and payload.diet != profile.diet:
        profile.diet = payload.diet
        changed_material_fields.append("diet")

    if payload.age is not None and payload.age != profile.age:
        profile.age = payload.age
        changed_material_fields.append("age")
    if payload.height_cm is not None and payload.height_cm != profile.height_cm:
        profile.height_cm = payload.height_cm
        changed_material_fields.append("height_cm")
    if payload.weight_kg is not None and payload.weight_kg != profile.weight_kg:
        profile.weight_kg = payload.weight_kg
        changed_material_fields.append("weight_kg")
    if payload.primary_goal is not None:
        profile.primary_goal = payload.primary_goal.strip() or None
    if payload.emergency_contact is not None:
        profile.emergency_contact = payload.emergency_contact.strip() or None
    if payload.specialty is not None and current_user.role == "trainer":
        profile.specialty = payload.specialty.strip() or None
    if payload.preferences is not None:
        cleaned_prefs = [p.strip() for p in payload.preferences if p and p.strip()][:100]
        if cleaned_prefs != list(profile.preferences or []):
            profile.preferences = cleaned_prefs
            changed_material_fields.append("preferences")
    if payload.recent_meal_ids is not None:
        cleaned_recent = [r.strip() for r in payload.recent_meal_ids if r and r.strip()][:100]
        if cleaned_recent != list(profile.recent_meal_ids or []):
            profile.recent_meal_ids = cleaned_recent
            changed_material_fields.append("recent_meal_ids")

    flagged = 0
    if changed_material_fields and current_user.role == "client":
        fields_label = ", ".join(changed_material_fields)
        flagged = mark_plans_stale(
            db,
            current_user.id,
            f"Client profile updated ({fields_label}); previous plans require regeneration and re-review.",
            actor=current_user,
            trigger=f"profile_changed:{fields_label}",
        )

    add_portal_audit(
        db,
        actor=current_user,
        action="profile_updated",
        entity_type="profile",
        entity_id=profile.id,
        summary="Profile settings updated",
        details={
            "material_fields_changed": changed_material_fields,
            "stale_plans_flagged": flagged,
        },
    )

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


@router.get("/audit", response_model=list[PortalAuditEventResponse])
def get_my_portal_audit(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return list(
        db.scalars(
            select(PortalAuditEvent)
            .where(PortalAuditEvent.subject_user_id == current_user.id)
            .order_by(PortalAuditEvent.created_at.desc(), PortalAuditEvent.id.desc())
            .limit(200)
        ).all()
    )


@router.get("/data-export")
def export_my_data(
    current_user: User = Depends(require_client),
    db: Session = Depends(get_db),
):
    """Export the authenticated client's own portal data (read-only)."""
    allergies = db.scalars(
        select(Allergy).where(Allergy.client_id == current_user.id).order_by(Allergy.id.asc())
    ).all()
    food_logs = db.scalars(
        select(FoodLog).where(FoodLog.client_id == current_user.id).order_by(FoodLog.log_date.asc(), FoodLog.id.asc())
    ).all()
    plans = db.scalars(
        select(MealPlan).where(MealPlan.client_id == current_user.id).order_by(MealPlan.id.asc())
    ).all()
    plan_ids = [p.id for p in plans]
    review_audits = (
        db.scalars(
            select(ReviewAudit)
            .where(ReviewAudit.meal_plan_id.in_(plan_ids))
            .order_by(ReviewAudit.id.asc())
        ).all()
        if plan_ids
        else []
    )
    return {
        "policy": "docs/DATA_RETENTION_POLICY.md",
        "training_notice": "Food logs are analysis inputs only and are never used automatically for model training.",
        "profile": serialize_profile(db, current_user).model_dump(mode="json"),
        "allergies": [
            {
                "id": a.id,
                "allergen_key": a.allergen_key,
                "raw_name": a.raw_name,
                "severity": a.severity,
                "reaction": a.reaction,
                "avoid_notes": a.avoid_notes,
                "diagnosed_year": a.diagnosed_year,
            }
            for a in allergies
        ],
        "food_logs": [serialize_food_log(f).model_dump(mode="json") for f in food_logs],
        "meal_plans": [serialize_meal_plan(db, p).model_dump(mode="json") for p in plans],
        "review_audits": [
            {
                "id": r.id,
                "meal_plan_id": r.meal_plan_id,
                "actor_role": r.actor_role,
                "action": r.action,
                "previous_status": r.previous_status,
                "new_status": r.new_status,
                "comment": r.comment,
                "created_at": r.created_at.isoformat(),
            }
            for r in review_audits
        ],
    }


@router.post("/delete-account")
def request_account_deletion(
    payload: DeleteAccountRequest,
    response: Response,
    current_user: User = Depends(require_client),
    db: Session = Depends(get_db),
):
    """Safely deactivate (and optionally anonymize) a client account on explicit request.

    Requires password re-authentication and exact confirmation string.
    Preserves immutable anonymized audit history for safety/compliance traceability.
    """
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Current password is incorrect.",
        )

    current_user.is_active = False
    anonymized = False
    if payload.purge_personal_data:
        profile = get_or_create_profile(db, current_user.id)
        db.query(Allergy).filter(Allergy.client_id == current_user.id).delete()
        db.query(FoodLog).filter(FoodLog.client_id == current_user.id).delete()
        profile.age = None
        profile.height_cm = None
        profile.weight_kg = None
        profile.primary_goal = None
        profile.emergency_contact = None
        profile.preferences = []
        profile.recent_meal_ids = []
        current_user.name = f"Deleted Client #{current_user.id}"
        current_user.email = f"deleted-{current_user.id}@anonymized.local"
        anonymized = True

    add_portal_audit(
        db,
        actor=current_user,
        action="account_deletion_requested",
        entity_type="user",
        entity_id=current_user.id,
        summary="Client requested account deactivation"
        + (" and personal data anonymization" if anonymized else ""),
        details={"purged_personal_data": anonymized},
    )
    db.commit()
    clear_auth_cookies(response)
    return {
        "status": "deactivated",
        "purged_personal_data": anonymized,
        "audit_retained": True,
    }
