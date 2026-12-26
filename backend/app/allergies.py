"""Allergy management endpoints aligned with the AI/ML engine vocabulary."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .aiml_bridge import get_allergen_vocabulary, normalize_allergen_name
from .auth import get_current_user
from .database import get_db
from .models import Allergy, User
from .schemas import AllergyCreate, AllergyResponse, AllergyUpdate
from .services import add_portal_audit, get_or_create_profile, mark_plans_stale, require_client

router = APIRouter(prefix="/allergies", tags=["Allergies"])


@router.get("/vocabulary")
def allergen_vocabulary():
    """Return the exact closed allergen vocabulary supported by the AI/ML engine."""
    return {
        "allergens": get_allergen_vocabulary(),
        "note": (
            "Tree nut aliases expand conservatively to tree_nut. "
            "Unknown allergen names are rejected to prevent silent misses."
        ),
    }


@router.get("", response_model=list[AllergyResponse])
def list_my_allergies(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role != "client":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Use /trainer/clients/{client_id}/allergies to view assigned clients' allergies",
        )
    return list(
        db.scalars(
            select(Allergy)
            .where(Allergy.client_id == current_user.id)
            .order_by(Allergy.severity.desc(), Allergy.allergen_key.asc())
        ).all()
    )


@router.post("", response_model=AllergyResponse, status_code=status.HTTP_201_CREATED)
def add_allergy(
    payload: AllergyCreate,
    current_user: User = Depends(require_client),
    db: Session = Depends(get_db),
):
    canonical = normalize_allergen_name(payload.name)
    if canonical is None:
        supported = ", ".join(item["key"] for item in get_allergen_vocabulary())
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                f"Unsupported allergen '{payload.name}'. Supported canonical keys: {supported}. "
                "Clarify with your trainer before planning."
            ),
        )

    existing = db.scalar(
        select(Allergy).where(
            Allergy.client_id == current_user.id,
            Allergy.allergen_key == canonical,
        )
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Allergy '{canonical}' is already recorded for your account",
        )

    profile = get_or_create_profile(db, current_user.id)
    profile.allergies_declared = True

    entry = Allergy(
        client_id=current_user.id,
        allergen_key=canonical,
        raw_name=payload.name.strip(),
        severity=payload.severity,
        reaction=payload.reaction.strip() if payload.reaction else None,
        avoid_notes=payload.avoid_notes.strip() if payload.avoid_notes else None,
        diagnosed_year=payload.diagnosed_year.strip() if payload.diagnosed_year else None,
    )
    db.add(entry)
    db.flush()
    flagged = mark_plans_stale(
        db,
        current_user.id,
        f"Allergy added ({canonical}); previous plans require re-screening.",
        actor=current_user,
        trigger="allergy_added",
    )
    add_portal_audit(
        db,
        actor=current_user,
        action="allergy_added",
        entity_type="allergy",
        entity_id=entry.id,
        summary=f"Added allergy '{canonical}' ({payload.severity})",
        details={"allergen_key": canonical, "severity": payload.severity, "stale_plans_flagged": flagged},
    )
    db.commit()
    db.refresh(entry)
    return entry


@router.post("/confirm-none")
def confirm_no_allergies(
    current_user: User = Depends(require_client),
    db: Session = Depends(get_db),
):
    """Explicitly mark that the client has reviewed and declared zero known allergies."""
    existing_count = len(
        db.scalars(select(Allergy.id).where(Allergy.client_id == current_user.id)).all()
    )
    if existing_count > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot confirm no allergies while allergy records exist.",
        )
    profile = get_or_create_profile(db, current_user.id)
    profile.allergies_declared = True
    add_portal_audit(
        db,
        actor=current_user,
        action="allergies_confirmed_none",
        entity_type="profile",
        entity_id=profile.id,
        summary="Client confirmed zero known food allergies",
    )
    db.commit()
    return {"allergies_declared": True, "allergies_count": 0}


@router.put("/{allergy_id}", response_model=AllergyResponse)
def update_allergy(
    allergy_id: int,
    payload: AllergyUpdate,
    current_user: User = Depends(require_client),
    db: Session = Depends(get_db),
):
    entry = db.get(Allergy, allergy_id)
    if not entry:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Allergy record not found")
    if entry.client_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot modify another client's allergy record",
        )

    if payload.severity is not None:
        entry.severity = payload.severity
    if payload.reaction is not None:
        entry.reaction = payload.reaction.strip() or None
    if payload.avoid_notes is not None:
        entry.avoid_notes = payload.avoid_notes.strip() or None
    if payload.diagnosed_year is not None:
        entry.diagnosed_year = payload.diagnosed_year.strip() or None

    flagged = mark_plans_stale(
        db,
        current_user.id,
        f"Allergy updated ({entry.allergen_key}); please review plans.",
        actor=current_user,
        trigger="allergy_updated",
    )
    add_portal_audit(
        db,
        actor=current_user,
        action="allergy_updated",
        entity_type="allergy",
        entity_id=entry.id,
        summary=f"Updated allergy '{entry.allergen_key}' ({entry.severity})",
        details={"allergen_key": entry.allergen_key, "severity": entry.severity, "stale_plans_flagged": flagged},
    )
    db.commit()
    db.refresh(entry)
    return entry


@router.delete("/{allergy_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_allergy(
    allergy_id: int,
    current_user: User = Depends(require_client),
    db: Session = Depends(get_db),
):
    entry = db.get(Allergy, allergy_id)
    if not entry:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Allergy record not found")
    if entry.client_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot delete another client's allergy record",
        )

    key = entry.allergen_key
    entry_id = entry.id
    db.delete(entry)
    flagged = mark_plans_stale(
        db,
        current_user.id,
        f"Allergy removed ({key}); please regenerate and re-review.",
        actor=current_user,
        trigger="allergy_deleted",
    )
    add_portal_audit(
        db,
        actor=current_user,
        action="allergy_deleted",
        entity_type="allergy",
        entity_id=entry_id,
        summary=f"Removed allergy '{key}'",
        details={"allergen_key": key, "stale_plans_flagged": flagged},
    )
    db.commit()
    return None
