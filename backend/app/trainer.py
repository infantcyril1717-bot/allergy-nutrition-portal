"""Trainer / Professional Review endpoints with strict assignment-based access control."""
from datetime import date, datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .database import get_db
from .models import Allergy, FoodLog, MealPlan, PortalAuditEvent, ReviewAudit, TrainerAssignment, User
from .schemas import (
    AllergyResponse,
    AssignClientRequest,
    FoodLogResponse,
    MealPlanResponse,
    NutritionBoundVersionResponse,
    NutritionTargetsUpdate,
    PortalAuditEventResponse,
    ReviewAuditResponse,
    TrainerReviewActionRequest,
)
from .services import (
    add_audit,
    add_portal_audit,
    apply_daily_targets,
    build_nutrition_summary,
    ensure_trainer_assigned,
    extract_daily_bounds,
    get_bound_version_history,
    get_latest_bound_version,
    get_or_create_profile,
    mark_plans_stale,
    record_bound_version,
    require_trainer,
    serialize_food_log,
    serialize_meal_plan,
    serialize_profile,
)

router = APIRouter(prefix="/trainer", tags=["Trainer / Professional Review"])


@router.get("/clients")
def list_assigned_clients(
    current_user: User = Depends(require_trainer),
    db: Session = Depends(get_db),
):
    assignments = db.scalars(
        select(TrainerAssignment)
        .where(TrainerAssignment.trainer_id == current_user.id)
        .order_by(TrainerAssignment.assigned_at.desc())
    ).all()

    results = []
    today = date.today()
    for a in assignments:
        client = db.get(User, a.client_id)
        if not client:
            continue
        profile = get_or_create_profile(db, client.id)
        allergy_keys = list(
            db.scalars(select(Allergy.allergen_key).where(Allergy.client_id == client.id)).all()
        )
        pending_count = len(
            db.scalars(
                select(MealPlan.id).where(
                    MealPlan.client_id == client.id,
                    MealPlan.review_status == "Pending Review",
                )
            ).all()
        )
        today_logs = db.scalars(
            select(FoodLog).where(FoodLog.client_id == client.id, FoodLog.log_date == today)
        ).all()
        today_kcal = round(sum(float(r.kcal or 0.0) for r in today_logs if r.nutrition_verified), 1)
        results.append({
            "id": client.id,
            "name": client.name,
            "email": client.email,
            "diet": profile.diet,
            "allergies_declared": profile.allergies_declared,
            "allergies": sorted(allergy_keys),
            "pending_reviews_count": pending_count,
            "today_calories": today_kcal,
            "today_entries_count": len(today_logs),
            "assigned_at": a.assigned_at,
            "notes": a.notes,
        })
    return results


@router.post("/assignments", status_code=status.HTTP_201_CREATED)
def assign_client_by_email(
    payload: AssignClientRequest,
    current_user: User = Depends(require_trainer),
    db: Session = Depends(get_db),
):
    email = payload.client_email.strip().lower()
    client = db.scalar(select(User).where(User.email == email, User.role == "client"))
    if not client:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Client account not found")

    existing = db.scalar(select(TrainerAssignment).where(TrainerAssignment.client_id == client.id))
    if existing:
        if existing.trainer_id == current_user.id:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Client is already assigned to you")
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Client is already assigned to another trainer",
        )

    assignment = TrainerAssignment(
        trainer_id=current_user.id,
        client_id=client.id,
        notes=payload.notes.strip() if payload.notes else None,
    )
    db.add(assignment)
    db.flush()
    add_portal_audit(
        db,
        actor=current_user,
        subject_user_id=client.id,
        action="client_assigned",
        entity_type="assignment",
        entity_id=assignment.id,
        summary=f"Assigned client {client.email} to trainer {current_user.email}",
        details={"trainer_id": current_user.id, "client_id": client.id},
    )
    db.commit()
    db.refresh(assignment)
    return {
        "assignment_id": assignment.id,
        "client_id": client.id,
        "client_name": client.name,
        "client_email": client.email,
        "assigned_at": assignment.assigned_at,
    }


@router.delete("/assignments/{client_id}", status_code=status.HTTP_204_NO_CONTENT)
def unassign_client(
    client_id: int,
    current_user: User = Depends(require_trainer),
    db: Session = Depends(get_db),
):
    assignment = ensure_trainer_assigned(db, current_user.id, client_id)
    add_portal_audit(
        db,
        actor=current_user,
        subject_user_id=client_id,
        action="client_unassigned",
        entity_type="assignment",
        entity_id=assignment.id,
        summary=f"Unassigned client #{client_id} from trainer {current_user.email}",
    )
    db.delete(assignment)
    db.commit()
    return None


@router.get("/clients/{client_id}")
def get_assigned_client_detail(
    client_id: int,
    target_date: Optional[date] = Query(default=None, alias="date"),
    current_user: User = Depends(require_trainer),
    db: Session = Depends(get_db),
):
    ensure_trainer_assigned(db, current_user.id, client_id)
    client = db.get(User, client_id)
    if not client:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Client not found")

    d = target_date or date.today()
    allergies = db.scalars(
        select(Allergy)
        .where(Allergy.client_id == client_id)
        .order_by(Allergy.severity.desc(), Allergy.allergen_key.asc())
    ).all()
    plans = db.scalars(
        select(MealPlan)
        .where(MealPlan.client_id == client_id)
        .order_by(MealPlan.created_at.desc(), MealPlan.id.desc())
    ).all()
    food_logs = db.scalars(
        select(FoodLog)
        .where(FoodLog.client_id == client_id, FoodLog.log_date == d)
        .order_by(FoodLog.consumed_at.asc(), FoodLog.id.asc())
    ).all()

    return {
        "profile": serialize_profile(db, client),
        "allergies": [AllergyResponse.model_validate(a) for a in allergies],
        "nutrition_summary": build_nutrition_summary(db, client_id, d),
        "food_logs": [serialize_food_log(f) for f in food_logs],
        "meal_plans": [serialize_meal_plan(db, p) for p in plans],
        "bound_history": [
            NutritionBoundVersionResponse.model_validate(v)
            for v in get_bound_version_history(db, client_id)
        ],
    }


@router.get("/clients/{client_id}/allergies", response_model=list[AllergyResponse])
def get_client_allergies(
    client_id: int,
    current_user: User = Depends(require_trainer),
    db: Session = Depends(get_db),
):
    ensure_trainer_assigned(db, current_user.id, client_id)
    return list(
        db.scalars(
            select(Allergy)
            .where(Allergy.client_id == client_id)
            .order_by(Allergy.severity.desc(), Allergy.allergen_key.asc())
        ).all()
    )


@router.get("/clients/{client_id}/food-logs", response_model=list[FoodLogResponse])
def get_client_food_logs(
    client_id: int,
    log_date: Optional[date] = Query(default=None, alias="date"),
    current_user: User = Depends(require_trainer),
    db: Session = Depends(get_db),
):
    ensure_trainer_assigned(db, current_user.id, client_id)
    stmt = select(FoodLog).where(FoodLog.client_id == client_id)
    if log_date is not None:
        stmt = stmt.where(FoodLog.log_date == log_date)
    stmt = stmt.order_by(FoodLog.log_date.desc(), FoodLog.consumed_at.asc(), FoodLog.id.asc())
    return [serialize_food_log(f) for f in db.scalars(stmt).all()]


@router.get("/clients/{client_id}/nutrition-summary")
def get_client_nutrition_summary(
    client_id: int,
    target_date: Optional[date] = Query(default=None, alias="date"),
    current_user: User = Depends(require_trainer),
    db: Session = Depends(get_db),
):
    ensure_trainer_assigned(db, current_user.id, client_id)
    return build_nutrition_summary(db, client_id, target_date or date.today())


@router.put("/clients/{client_id}/targets")
def set_client_professional_targets(
    client_id: int,
    payload: NutritionTargetsUpdate,
    current_user: User = Depends(require_trainer),
    db: Session = Depends(get_db),
):
    ensure_trainer_assigned(db, current_user.id, client_id)
    client = db.get(User, client_id)
    if not client:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Client not found")

    profile = get_or_create_profile(db, client.id)
    previous_bounds = extract_daily_bounds(profile)
    new_bounds = apply_daily_targets(profile, payload, actor=current_user)
    stale_count = mark_plans_stale(
        db,
        client.id,
        "Trainer updated professional nutrition bounds; regenerate and re-review plans.",
        actor=current_user,
        trigger="nutrition_bounds_updated",
    )
    version_entry = record_bound_version(
        db,
        client_id=client.id,
        actor=current_user,
        daily_bounds=new_bounds,
        note=payload.note,
        stale_plans_flagged=stale_count,
    )
    db.flush()
    add_portal_audit(
        db,
        actor=current_user,
        subject_user_id=client.id,
        action="nutrition_targets_updated",
        entity_type="nutrition_bounds",
        entity_id=version_entry.id,
        summary=f"Updated daily nutrition bounds to v{version_entry.version}",
        details={
            "version": version_entry.version,
            "previous_bounds": previous_bounds,
            "new_bounds": new_bounds,
            "note": payload.note,
            "stale_plans_flagged": stale_count,
        },
    )
    db.commit()
    db.refresh(version_entry)
    return {
        "profile": serialize_profile(db, client),
        "version_entry": NutritionBoundVersionResponse.model_validate(version_entry),
        "stale_plans_flagged": stale_count,
    }


@router.get("/clients/{client_id}/targets/history", response_model=list[NutritionBoundVersionResponse])
def get_client_targets_history(
    client_id: int,
    current_user: User = Depends(require_trainer),
    db: Session = Depends(get_db),
):
    ensure_trainer_assigned(db, current_user.id, client_id)
    return get_bound_version_history(db, client_id)


@router.get("/reviews", response_model=list[MealPlanResponse])
def list_assigned_client_reviews(
    review_status: Optional[str] = Query(default=None, alias="status"),
    current_user: User = Depends(require_trainer),
    db: Session = Depends(get_db),
):
    assigned_client_ids = list(
        db.scalars(
            select(TrainerAssignment.client_id).where(
                TrainerAssignment.trainer_id == current_user.id
            )
        ).all()
    )
    if not assigned_client_ids:
        return []

    stmt = select(MealPlan).where(MealPlan.client_id.in_(assigned_client_ids))
    if review_status:
        stmt = stmt.where(MealPlan.review_status == review_status)
    stmt = stmt.order_by(MealPlan.updated_at.desc(), MealPlan.id.desc())
    plans = db.scalars(stmt).all()
    return [serialize_meal_plan(db, p) for p in plans]


_ALLOWED_REVIEW_TRANSITIONS: dict[str, set[str]] = {
    "approve": {"Pending Review"},
    "reject": {"Pending Review"},
    "request_revision": {"Pending Review", "Approved"},
}


@router.post("/plans/{plan_id}/review", response_model=MealPlanResponse)
def review_meal_plan(
    plan_id: int,
    payload: TrainerReviewActionRequest,
    current_user: User = Depends(require_trainer),
    db: Session = Depends(get_db),
):
    stmt = select(MealPlan).where(MealPlan.id == plan_id)
    if db.bind and db.bind.dialect.name == "postgresql":
        stmt = stmt.with_for_update()
    plan = db.scalar(stmt)
    if not plan:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Meal plan not found")
    ensure_trainer_assigned(db, current_user.id, plan.client_id)

    action_to_status = {
        "approve": "Approved",
        "reject": "Rejected",
        "request_revision": "Needs Revision",
    }
    new_status = action_to_status[payload.action]
    allowed_prev = _ALLOWED_REVIEW_TRANSITIONS[payload.action]

    if payload.expected_version is not None and int(plan.version or 1) != payload.expected_version:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Plan was updated concurrently by another request. Please refresh and review again.",
        )

    if plan.review_status not in allowed_prev:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Invalid review transition: cannot perform '{payload.action}' while plan status is "
                f"'{plan.review_status}'."
            ),
        )

    if payload.action == "approve":
        if plan.engine_status != "CANDIDATE_GENERATED":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot approve a plan that was blocked or had no eligible candidate generated.",
            )
        if plan.is_stale:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot approve a stale plan. Ask the client to regenerate with updated data.",
            )
        if plan.normalized_allergies:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot approve unverified plan for a client with declared allergies.",
            )

    prev = plan.review_status
    prev_version = int(plan.version or 1)
    comment = payload.comment.strip()
    now = datetime.now(timezone.utc)

    updated = db.execute(
        update(MealPlan)
        .where(
            MealPlan.id == plan.id,
            MealPlan.review_status == prev,
            MealPlan.version == prev_version,
        )
        .values(
            review_status=new_status,
            reviewer_id=current_user.id,
            reviewer_comment=comment,
            reviewed_at=now,
            version=prev_version + 1,
        )
    )
    if updated.rowcount != 1:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Concurrent review conflict detected. Please refresh and verify the latest plan status.",
        )

    add_audit(
        db,
        meal_plan_id=plan.id,
        actor=current_user,
        action=payload.action,
        previous_status=prev,
        new_status=new_status,
        comment=comment,
        details={
            "engine_status": plan.engine_status,
            "normalized_allergies": plan.normalized_allergies,
            "selected_plan_index": plan.selected_plan_index,
            "bounds_version": get_latest_bound_version(db, plan.client_id),
            "previous_version": prev_version,
        },
    )
    db.commit()
    db.expire_all()
    refreshed = db.get(MealPlan, plan_id)
    return serialize_meal_plan(db, refreshed)  # type: ignore[arg-type]


@router.get("/clients/{client_id}/audit", response_model=list[PortalAuditEventResponse])
def get_client_portal_audit(
    client_id: int,
    current_user: User = Depends(require_trainer),
    db: Session = Depends(get_db),
):
    ensure_trainer_assigned(db, current_user.id, client_id)
    return list(
        db.scalars(
            select(PortalAuditEvent)
            .where(PortalAuditEvent.subject_user_id == client_id)
            .order_by(PortalAuditEvent.created_at.desc(), PortalAuditEvent.id.desc())
            .limit(200)
        ).all()
    )


@router.get("/plans/{plan_id}/audit", response_model=list[ReviewAuditResponse])
def get_trainer_plan_audit(
    plan_id: int,
    current_user: User = Depends(require_trainer),
    db: Session = Depends(get_db),
):
    plan = db.get(MealPlan, plan_id)
    if not plan:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Meal plan not found")
    ensure_trainer_assigned(db, current_user.id, plan.client_id)
    return list(
        db.scalars(
            select(ReviewAudit)
            .where(ReviewAudit.meal_plan_id == plan.id)
            .order_by(ReviewAudit.created_at.asc(), ReviewAudit.id.asc())
        ).all()
    )
