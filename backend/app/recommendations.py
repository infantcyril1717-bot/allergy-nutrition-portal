"""AI/ML meal recommendation, replacement, recheck, and client submission endpoints."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .aiml_bridge import get_catalogue, get_engine_info, recheck_day, recommend
from .auth import get_current_user
from .database import get_db
from .models import MealPlan, ReviewAudit, User
from .schemas import (
    GenerateRecommendationRequest,
    MealPlanResponse,
    RecheckDayRequest,
    ReplaceMealRequest,
    ReviewAuditResponse,
    SelectPlanOptionRequest,
)
from .services import (
    add_audit,
    build_engine_request,
    ensure_client_read_access,
    get_latest_bound_version,
    require_client,
    serialize_meal_plan,
)

router = APIRouter(prefix="/recommendations", tags=["AI/ML Recommendations"])


def _get_plan_with_access(db: Session, actor: User, plan_id: int) -> MealPlan:
    plan = db.get(MealPlan, plan_id)
    if not plan:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Meal plan not found")
    ensure_client_read_access(db, actor, plan.client_id)
    return plan


@router.get("/engine-info")
def engine_info():
    """Return metadata and safety limitations for the integrated AI/ML engine."""
    return get_engine_info()


@router.get("", response_model=list[MealPlanResponse])
def list_my_recommendations(
    current_user: User = Depends(require_client),
    db: Session = Depends(get_db),
):
    plans = db.scalars(
        select(MealPlan)
        .where(MealPlan.client_id == current_user.id)
        .order_by(MealPlan.created_at.desc(), MealPlan.id.desc())
    ).all()
    return [serialize_meal_plan(db, p) for p in plans]


@router.get("/{plan_id}", response_model=MealPlanResponse)
def get_recommendation(
    plan_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    plan = _get_plan_with_access(db, current_user, plan_id)
    return serialize_meal_plan(db, plan)


@router.get("/{plan_id}/audit", response_model=list[ReviewAuditResponse])
def get_plan_audit_history(
    plan_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    plan = _get_plan_with_access(db, current_user, plan_id)
    return list(
        db.scalars(
            select(ReviewAudit)
            .where(ReviewAudit.meal_plan_id == plan.id)
            .order_by(ReviewAudit.created_at.asc(), ReviewAudit.id.asc())
        ).all()
    )


@router.post("/generate", response_model=MealPlanResponse, status_code=status.HTTP_201_CREATED)
def generate_recommendation(
    payload: GenerateRecommendationRequest,
    current_user: User = Depends(require_client),
    db: Session = Depends(get_db),
):
    """Call the teammate's actual AI/ML recommendation engine using trusted DB state."""
    request_payload, allergy_keys = build_engine_request(
        db, current_user.id, top_k=payload.top_k
    )

    try:
        catalogue = get_catalogue()
        result = recommend(request_payload, catalogue=catalogue)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Recommendation engine encountered an internal error. No unchecked plan was generated.",
        )

    if result["status"] == "INVALID_INPUT":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=result.get("message", "Invalid recommendation request"),
        )

    title = payload.title.strip() if payload.title else f"AI Meal Plan ({datetime.now(timezone.utc).strftime('%d %b %Y')})"
    plan = MealPlan(
        client_id=current_user.id,
        title=title,
        request_snapshot=request_payload,
        engine_status=result["status"],
        catalogue_version=result.get("catalogue_version"),
        normalized_allergies=result.get("normalized_allergies", allergy_keys),
        result_payload=result,
        selected_plan_index=0,
        review_status="Draft",
        is_stale=False,
    )
    db.add(plan)
    db.flush()

    add_audit(
        db,
        meal_plan_id=plan.id,
        actor=current_user,
        action="generated",
        previous_status=None,
        new_status="Draft",
        comment=result.get("message"),
        details={
            "engine_status": result["status"],
            "plans_count": len(result.get("plans", [])),
            "allergies_screened": allergy_keys,
            "catalogue_version": result.get("catalogue_version"),
            "bounds_version": get_latest_bound_version(db, current_user.id),
            "daily_bounds": request_payload.get("daily_bounds"),
        },
    )
    db.commit()
    db.refresh(plan)
    return serialize_meal_plan(db, plan)


@router.post("/{plan_id}/select-option", response_model=MealPlanResponse)
def select_plan_option(
    plan_id: int,
    payload: SelectPlanOptionRequest,
    current_user: User = Depends(require_client),
    db: Session = Depends(get_db),
):
    plan = db.get(MealPlan, plan_id)
    if not plan:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Meal plan not found")
    if plan.client_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot modify another client's plan")

    options = plan.result_payload.get("plans", [])
    if payload.selected_plan_index >= len(options):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Invalid plan option index")

    plan.selected_plan_index = payload.selected_plan_index
    db.commit()
    db.refresh(plan)
    return serialize_meal_plan(db, plan)


@router.post("/{plan_id}/replace", response_model=MealPlanResponse, status_code=status.HTTP_201_CREATED)
def replace_meal_in_plan(
    plan_id: int,
    payload: ReplaceMealRequest,
    current_user: User = Depends(require_client),
    db: Session = Depends(get_db),
):
    """Request a single-slot meal replacement via the AI/ML engine, re-screening all locked meals."""
    source_plan = db.get(MealPlan, plan_id)
    if not source_plan:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Meal plan not found")
    if source_plan.client_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot modify another client's plan")

    options = source_plan.result_payload.get("plans", [])
    if not options or payload.plan_index >= len(options):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Selected plan has no generated meal options to replace.",
        )

    current_meals = options[payload.plan_index]["meals"]
    replace_spec = {
        "current": current_meals,
        "slot": payload.slot,
        "feedback": payload.feedback,
    }
    request_payload, allergy_keys = build_engine_request(
        db, current_user.id, top_k=3, replace=replace_spec
    )

    try:
        result = recommend(request_payload, catalogue=get_catalogue())
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Recommendation engine encountered an internal error during replacement.",
        )

    if result["status"] == "INVALID_INPUT":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=result.get("message", "Invalid replacement request"),
        )

    new_plan = MealPlan(
        client_id=current_user.id,
        title=f"{source_plan.title} ({payload.slot} swap)",
        request_snapshot=request_payload,
        engine_status=result["status"],
        catalogue_version=result.get("catalogue_version"),
        normalized_allergies=result.get("normalized_allergies", allergy_keys),
        result_payload=result,
        selected_plan_index=0,
        review_status="Draft",
        is_stale=False,
    )
    db.add(new_plan)
    db.flush()
    add_audit(
        db,
        meal_plan_id=new_plan.id,
        actor=current_user,
        action="generated_replacement",
        previous_status=None,
        new_status="Draft",
        comment=f"Replaced {payload.slot} ({payload.feedback}): {result.get('message')}",
        details={
            "source_plan_id": source_plan.id,
            "replace": replace_spec,
            "bounds_version": get_latest_bound_version(db, current_user.id),
            "daily_bounds": request_payload.get("daily_bounds"),
        },
    )
    db.commit()
    db.refresh(new_plan)
    return serialize_meal_plan(db, new_plan)


@router.post("/recheck-day")
def recheck_custom_day(
    payload: RecheckDayRequest,
    current_user: User = Depends(require_client),
    db: Session = Depends(get_db),
):
    """Run the engine's exact fixed-day recheck against current trusted allergies and bounds."""
    request_payload, _ = build_engine_request(db, current_user.id, top_k=1)
    day = {
        "breakfast": payload.breakfast,
        "lunch": payload.lunch,
        "dinner": payload.dinner,
    }
    try:
        result = recheck_day(request_payload, day, catalogue=get_catalogue())
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Engine failed to recheck the selected day.",
        )
    if result["status"] == "INVALID_INPUT":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=result.get("message", "Invalid meal selection"),
        )
    return result


@router.post("/{plan_id}/submit", response_model=MealPlanResponse)
def submit_plan_for_review(
    plan_id: int,
    current_user: User = Depends(require_client),
    db: Session = Depends(get_db),
):
    """Submit a candidate meal plan draft for professional trainer review."""
    plan = db.get(MealPlan, plan_id)
    if not plan:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Meal plan not found")
    if plan.client_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot submit another client's plan")

    if plan.engine_status != "CANDIDATE_GENERATED":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Only plans with status CANDIDATE_GENERATED can be submitted for approval. "
                "Blocked or incomplete outputs cannot be approved."
            ),
        )
    if plan.is_stale:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This plan is stale because allergies, diet, or targets changed. Regenerate first.",
        )
    if plan.review_status == "Approved":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Plan is already approved")

    prev = plan.review_status
    plan.review_status = "Pending Review"
    plan.submitted_at = datetime.now(timezone.utc)
    add_audit(
        db,
        meal_plan_id=plan.id,
        actor=current_user,
        action="submitted",
        previous_status=prev,
        new_status="Pending Review",
        comment="Submitted draft meal plan for trainer review",
    )
    db.commit()
    db.refresh(plan)
    return serialize_meal_plan(db, plan)
