"""Shared domain helpers for profiles, RBAC, stale-plan invalidation, and summaries."""
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from fastapi import Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .auth import get_current_user
from .models import (
    Allergy,
    ClientProfile,
    FoodLog,
    MealPlan,
    NutritionBoundVersion,
    PortalAuditEvent,
    ReviewAudit,
    TrainerAssignment,
    User,
)
from .schemas import AssignedTrainerInfo, FoodLogResponse, MealPlanResponse, NutritionTargetsUpdate, ProfileResponse


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def require_client(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != "client":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Client role required for this action",
        )
    return current_user


def require_trainer(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != "trainer":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Trainer role required for this action",
        )
    return current_user


def ensure_trainer_assigned(db: Session, trainer_id: int, client_id: int) -> TrainerAssignment:
    assignment = db.scalar(
        select(TrainerAssignment).where(
            TrainerAssignment.trainer_id == trainer_id,
            TrainerAssignment.client_id == client_id,
        )
    )
    if not assignment:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not assigned to this client",
        )
    return assignment


def ensure_client_read_access(db: Session, actor: User, client_id: int) -> None:
    if actor.role == "client":
        if actor.id != client_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cannot access another client's records",
            )
        return
    if actor.role == "trainer":
        ensure_trainer_assigned(db, actor.id, client_id)
        return
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")


def get_or_create_profile(db: Session, user_id: int) -> ClientProfile:
    profile = db.scalar(select(ClientProfile).where(ClientProfile.user_id == user_id))
    if profile is None:
        profile = ClientProfile(
            user_id=user_id,
            diet="vegetarian",
            allergies_declared=False,
            preferences=[],
            recent_meal_ids=[],
        )
        db.add(profile)
        db.commit()
        db.refresh(profile)
    return profile


def extract_daily_bounds(profile: ClientProfile) -> dict[str, dict[str, float]]:
    bounds: dict[str, dict[str, float]] = {}
    mapping = {
        "kcal": (profile.target_kcal_min, profile.target_kcal_max),
        "protein_g": (profile.target_protein_min, profile.target_protein_max),
        "carbs_g": (profile.target_carbs_min, profile.target_carbs_max),
        "fat_g": (profile.target_fat_min, profile.target_fat_max),
    }
    for nutrient, (low, high) in mapping.items():
        pair: dict[str, float] = {}
        if low is not None:
            pair["min"] = round(float(low), 3)
        if high is not None:
            pair["max"] = round(float(high), 3)
        if pair:
            bounds[nutrient] = pair
    return bounds


_BOUND_FIELD_MAP = {
    "kcal": "kcal",
    "protein_g": "protein",
    "carbs_g": "carbs",
    "fat_g": "fat",
}


def apply_daily_targets(
    profile: ClientProfile,
    targets: NutritionTargetsUpdate,
    actor: User,
) -> dict[str, dict[str, float]]:
    """Safely merge partial nutrition bound updates without wiping omitted fields.

    Validates min <= max against the merged persisted state for every nutrient.
    Returns the resulting complete daily_bounds dictionary.
    """
    clear_set = set(targets.clear_nutrients or [])
    for nutrient, prefix in _BOUND_FIELD_MAP.items():
        if nutrient in clear_set:
            setattr(profile, f"target_{prefix}_min", None)
            setattr(profile, f"target_{prefix}_max", None)
            continue

        incoming = getattr(targets, nutrient)
        if incoming is None:
            # Field omitted -> retain existing stored min and max values.
            continue

        current_min = getattr(profile, f"target_{prefix}_min")
        current_max = getattr(profile, f"target_{prefix}_max")
        new_min = incoming.min if "min" in incoming.model_fields_set else current_min
        new_max = incoming.max if "max" in incoming.model_fields_set else current_max

        # Treat explicit None for a single side in a partial payload as retaining existing value
        # unless the caller explicitly asked to clear via clear_nutrients.
        if incoming.min is None and "min" in incoming.model_fields_set and incoming.max is not None:
            new_min = current_min
        if incoming.max is None and "max" in incoming.model_fields_set and incoming.min is not None:
            new_max = current_max

        if new_min is not None and new_max is not None and new_min > new_max:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=(
                    f"Invalid bounds for {nutrient}: minimum ({new_min}) cannot exceed "
                    f"maximum ({new_max}) after merging with existing values."
                ),
            )

        setattr(profile, f"target_{prefix}_min", round(float(new_min), 3) if new_min is not None else None)
        setattr(profile, f"target_{prefix}_max", round(float(new_max), 3) if new_max is not None else None)

    merged = extract_daily_bounds(profile)
    profile.targets_set_by_user_id = actor.id
    profile.targets_source = "trainer_professional" if actor.role == "trainer" else "client_self_entered"
    profile.targets_updated_at = utcnow()
    return merged


def get_latest_bound_version(db: Session, client_id: int) -> Optional[int]:
    latest = db.scalar(
        select(NutritionBoundVersion.version)
        .where(NutritionBoundVersion.client_id == client_id)
        .order_by(NutritionBoundVersion.version.desc())
        .limit(1)
    )
    return int(latest) if latest is not None else None


def get_bound_version_history(db: Session, client_id: int) -> list[NutritionBoundVersion]:
    return list(
        db.scalars(
            select(NutritionBoundVersion)
            .where(NutritionBoundVersion.client_id == client_id)
            .order_by(NutritionBoundVersion.version.desc())
        ).all()
    )


def record_bound_version(
    db: Session,
    *,
    client_id: int,
    actor: User,
    daily_bounds: dict[str, dict[str, float]],
    note: Optional[str],
    stale_plans_flagged: int,
) -> NutritionBoundVersion:
    current_max = get_latest_bound_version(db, client_id) or 0
    entry = NutritionBoundVersion(
        client_id=client_id,
        version=current_max + 1,
        daily_bounds=daily_bounds,
        updated_by_id=actor.id,
        updated_by_name=actor.name,
        updated_by_role=actor.role,
        note=note.strip() if note and note.strip() else None,
        stale_plans_flagged=stale_plans_flagged,
    )
    db.add(entry)
    return entry


def mark_plans_stale(
    db: Session,
    client_id: int,
    reason: str,
    *,
    actor: Optional[User] = None,
    trigger: str = "material_change",
) -> int:
    """Flag non-rejected plans as stale and revoke active Approved status on material changes.

    Material change policy:
    - Any previously Approved plan is downgraded to Needs Revision so an outdated
      approval can never silently remain valid after allergies, diet, preferences,
      recent meal history, nutrition bounds, or relevant profile metrics change.
    - Every invalidated plan records a `stale_invalidated` audit entry.
    """
    plans = db.scalars(
        select(MealPlan).where(
            MealPlan.client_id == client_id,
            MealPlan.review_status.in_(["Draft", "Pending Review", "Needs Revision", "Approved"]),
        )
    ).all()
    now = utcnow()
    flagged = 0
    for plan in plans:
        was_approved = plan.review_status == "Approved"
        already_stale = plan.is_stale
        if already_stale and not was_approved:
            continue
        prev_status = plan.review_status
        plan.is_stale = True
        plan.stale_reason = reason[:255]
        plan.invalidated_at = now
        if was_approved:
            plan.review_status = "Needs Revision"
        plan.version = (plan.version or 1) + 1
        flagged += 1
        if actor is not None:
            add_audit(
                db,
                meal_plan_id=plan.id,
                actor=actor,
                action="stale_invalidated",
                previous_status=prev_status,
                new_status=plan.review_status,
                comment=reason,
                details={
                    "trigger": trigger,
                    "approval_revoked": was_approved,
                },
            )
    return flagged


def add_portal_audit(
    db: Session,
    *,
    actor: User,
    action: str,
    entity_type: str,
    subject_user_id: Optional[int] = None,
    entity_id: Optional[int] = None,
    summary: Optional[str] = None,
    details: Optional[dict] = None,
) -> PortalAuditEvent:
    entry = PortalAuditEvent(
        subject_user_id=subject_user_id if subject_user_id is not None else actor.id,
        actor_id=actor.id,
        actor_role=actor.role,
        actor_name=actor.name,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        summary=summary,
        details=details,
    )
    db.add(entry)
    return entry


def add_audit(
    db: Session,
    meal_plan_id: int,
    actor: User,
    action: str,
    previous_status: Optional[str],
    new_status: Optional[str],
    comment: Optional[str] = None,
    details: Optional[dict] = None,
) -> ReviewAudit:
    entry = ReviewAudit(
        meal_plan_id=meal_plan_id,
        actor_id=actor.id,
        actor_role=actor.role,
        actor_name=actor.name,
        action=action,
        previous_status=previous_status,
        new_status=new_status,
        comment=comment,
        details=details,
    )
    db.add(entry)
    return entry


def serialize_profile(db: Session, user: User) -> ProfileResponse:
    profile = get_or_create_profile(db, user.id)
    allergies_count = len(
        db.scalars(select(Allergy.id).where(Allergy.client_id == user.id)).all()
    )
    assigned_trainer: Optional[AssignedTrainerInfo] = None
    if user.role == "client":
        assignment = db.scalar(
            select(TrainerAssignment).where(TrainerAssignment.client_id == user.id)
        )
        if assignment:
            trainer = db.get(User, assignment.trainer_id)
            if trainer:
                t_profile = get_or_create_profile(db, trainer.id)
                assigned_trainer = AssignedTrainerInfo(
                    id=trainer.id,
                    name=trainer.name,
                    email=trainer.email,
                    specialty=t_profile.specialty,
                    assigned_at=assignment.assigned_at,
                )

    return ProfileResponse(
        id=user.id,
        name=user.name,
        email=user.email,
        role=user.role,  # type: ignore[arg-type]
        is_active=user.is_active,
        diet=profile.diet,
        age=profile.age,
        height_cm=profile.height_cm,
        weight_kg=profile.weight_kg,
        primary_goal=profile.primary_goal,
        emergency_contact=profile.emergency_contact,
        specialty=profile.specialty,
        allergies_declared=profile.allergies_declared,
        allergies_count=allergies_count,
        preferences=list(profile.preferences or []),
        recent_meal_ids=list(profile.recent_meal_ids or []),
        daily_bounds=extract_daily_bounds(profile),
        targets_version=get_latest_bound_version(db, user.id) if user.role == "client" else None,
        targets_source=profile.targets_source,
        targets_updated_at=profile.targets_updated_at,
        assigned_trainer=assigned_trainer,
    )


def serialize_food_log(entry: FoodLog) -> FoodLogResponse:
    if entry.nutrition_source == "usda_sr_legacy_2018_04" and entry.nutrition_verified:
        ver_status = "usda_verified"
    elif entry.nutrition_source == "manual_label":
        ver_status = "manual_label_unverified"
    else:
        ver_status = "unverified"
    return FoodLogResponse(
        id=entry.id,
        client_id=entry.client_id,
        food_name=entry.food_name,
        usda_fdc_id=entry.usda_fdc_id,
        quantity=entry.quantity,
        unit=entry.unit,
        grams_equivalent=entry.grams_equivalent,
        conversion_note=entry.conversion_note,
        meal_type=entry.meal_type,
        log_date=entry.log_date,
        consumed_at=entry.consumed_at,
        kcal=entry.kcal,
        protein_g=entry.protein_g,
        carbs_g=entry.carbs_g,
        fat_g=entry.fat_g,
        nutrition_verified=(ver_status == "usda_verified"),
        nutrition_source=entry.nutrition_source,
        nutrition_verification_status=ver_status,
        notes=entry.notes,
        created_at=entry.created_at,
        updated_at=entry.updated_at,
    )


def serialize_meal_plan(db: Session, plan: MealPlan) -> MealPlanResponse:
    client = db.get(User, plan.client_id)
    reviewer = db.get(User, plan.reviewer_id) if plan.reviewer_id else None
    return MealPlanResponse(
        id=plan.id,
        client_id=plan.client_id,
        client_name=client.name if client else None,
        title=plan.title,
        engine_status=plan.engine_status,
        catalogue_version=plan.catalogue_version,
        normalized_allergies=list(plan.normalized_allergies or []),
        request_snapshot=plan.request_snapshot,
        result_payload=plan.result_payload,
        selected_plan_index=plan.selected_plan_index,
        review_status=plan.review_status,
        is_stale=plan.is_stale,
        stale_reason=plan.stale_reason,
        invalidated_at=plan.invalidated_at,
        version=int(plan.version or 1),
        reviewer_id=plan.reviewer_id,
        reviewer_name=reviewer.name if reviewer else None,
        reviewer_comment=plan.reviewer_comment,
        submitted_at=plan.submitted_at,
        reviewed_at=plan.reviewed_at,
        created_at=plan.created_at,
        updated_at=plan.updated_at,
    )


def build_nutrition_summary(db: Session, client_id: int, target_date: date) -> dict:
    """Calculate verified daily nutrition totals, meal breakdown, target comparison, and 7-day history."""
    profile = get_or_create_profile(db, client_id)
    bounds = extract_daily_bounds(profile)

    day_logs = db.scalars(
        select(FoodLog)
        .where(FoodLog.client_id == client_id, FoodLog.log_date == target_date)
        .order_by(FoodLog.consumed_at.asc(), FoodLog.id.asc())
    ).all()

    def _sum_logs(logs: list[FoodLog]) -> dict:
        usda_rows = [
            row for row in logs
            if row.nutrition_source == "usda_sr_legacy_2018_04" and row.nutrition_verified
        ]
        label_rows = [row for row in logs if row.nutrition_source == "manual_label"]
        counted = usda_rows + label_rows
        return {
            "kcal": round(sum(float(r.kcal or 0.0) for r in counted), 1),
            "protein_g": round(sum(float(r.protein_g or 0.0) for r in counted), 2),
            "carbs_g": round(sum(float(r.carbs_g or 0.0) for r in counted), 2),
            "fat_g": round(sum(float(r.fat_g or 0.0) for r in counted), 2),
            "usda_verified_kcal": round(sum(float(r.kcal or 0.0) for r in usda_rows), 1),
            "label_kcal": round(sum(float(r.kcal or 0.0) for r in label_rows), 1),
            "entries_count": len(logs),
            "verified_entries_count": len(usda_rows),
            "usda_verified_entries_count": len(usda_rows),
            "label_entries_count": len(label_rows),
            "unverified_entries_count": len(logs) - len(counted),
        }

    totals = _sum_logs(day_logs)

    meal_breakdown = {}
    for meal_type in ("breakfast", "lunch", "dinner", "snacks"):
        meal_rows = [row for row in day_logs if row.meal_type == meal_type]
        meal_breakdown[meal_type] = _sum_logs(meal_rows)

    comparisons = {}
    for nutrient in ("kcal", "protein_g", "carbs_g", "fat_g"):
        value = totals[nutrient]
        limit = bounds.get(nutrient)
        if not limit:
            comparisons[nutrient] = {"actual": value, "min": None, "max": None, "status": "no_target"}
            continue
        low = limit.get("min")
        high = limit.get("max")
        if low is not None and value < low:
            status_label = "below_min"
        elif high is not None and value > high:
            status_label = "above_max"
        else:
            status_label = "within_target"
        comparisons[nutrient] = {"actual": value, "min": low, "max": high, "status": status_label}

    start_date = target_date - timedelta(days=6)
    week_logs = db.scalars(
        select(FoodLog).where(
            FoodLog.client_id == client_id,
            FoodLog.log_date >= start_date,
            FoodLog.log_date <= target_date,
        )
    ).all()

    by_date: dict[date, list[FoodLog]] = {}
    for row in week_logs:
        by_date.setdefault(row.log_date, []).append(row)

    weekly_history = []
    for offset in range(7):
        d = start_date + timedelta(days=offset)
        day_sum = _sum_logs(by_date.get(d, []))
        weekly_history.append({
            "date": d.isoformat(),
            "day": d.strftime("%a"),
            "kcal": day_sum["kcal"],
            "protein_g": day_sum["protein_g"],
            "carbs_g": day_sum["carbs_g"],
            "fat_g": day_sum["fat_g"],
            "entries_count": day_sum["entries_count"],
        })

    return {
        "date": target_date.isoformat(),
        "totals": totals,
        "meal_breakdown": meal_breakdown,
        "targets": bounds,
        "targets_version": get_latest_bound_version(db, client_id),
        "targets_source": profile.targets_source,
        "comparisons": comparisons,
        "weekly_history": weekly_history,
        "calculation_note": (
            "USDA-verified entries use offline USDA FoodData Central SR Legacy (April 2018) calculations. "
            "User-entered label values are tracked separately as manual_label_unverified (not independently verified). "
            "Unidentified custom foods are excluded from macro totals and never assigned invented values."
        ),
    }


def build_engine_request(
    db: Session,
    client_id: int,
    *,
    top_k: int = 3,
    replace: Optional[dict] = None,
) -> tuple[dict, list[str]]:
    """Build a strictly trusted AI/ML contract v1.0 request from PostgreSQL state."""
    profile = get_or_create_profile(db, client_id)
    allergies = db.scalars(
        select(Allergy).where(Allergy.client_id == client_id).order_by(Allergy.allergen_key.asc())
    ).all()
    allergy_keys = sorted({a.allergen_key for a in allergies})

    if not profile.allergies_declared and not allergy_keys:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Please complete your allergy declaration first (either add your allergies "
                "or explicitly confirm you have none) before generating meal recommendations."
            ),
        )

    bounds = extract_daily_bounds(profile)
    if not bounds:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Daily nutrition bounds (calories or macronutrients) must be configured "
                "by your assigned trainer before calling the recommendation engine."
            ),
        )

    request_payload: dict = {
        "profile": {
            "adult": True,
            "synthetic": True,
            "diet": profile.diet,
            "allergies": allergy_keys,
            "preferences": list(profile.preferences or [])[:100],
            "recent": list(profile.recent_meal_ids or [])[:100],
        },
        "daily_bounds": bounds,
        "top_k": top_k,
    }
    if replace is not None:
        request_payload["replace"] = replace
    return request_payload, allergy_keys
