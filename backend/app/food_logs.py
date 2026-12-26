"""Daily food tracking and nutrition summary endpoints."""
from datetime import date, datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .auth import get_current_user
from .database import get_db
from .models import FoodLog, User
from .schemas import FoodLogCreate, FoodLogResponse, FoodLogUpdate
from .services import build_nutrition_summary, require_client, serialize_food_log
from .usda_service import calculate_usda_nutrition, compute_grams

router = APIRouter(tags=["Food Tracking & Nutrition"])


def _resolve_nutrition(
    *,
    usda_fdc_id: Optional[str],
    food_name: str,
    quantity: float,
    unit: str,
    grams_per_serving: Optional[float],
    manual_kcal: Optional[float],
    manual_protein_g: Optional[float],
    manual_carbs_g: Optional[float],
    manual_fat_g: Optional[float],
) -> dict:
    # 1. Preferred: real offline USDA SR Legacy lookup + documented gram conversion
    if usda_fdc_id:
        calc = calculate_usda_nutrition(
            usda_fdc_id, quantity, unit, grams_override=grams_per_serving
        )
        if not calc["found"]:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"USDA FDC ID '{usda_fdc_id}' was not found in the SR Legacy catalogue.",
            )
        return {
            "food_name": food_name.strip() or calc["food"]["description"],
            "usda_fdc_id": calc["food"]["fdc_id"],
            "grams_equivalent": calc["grams_equivalent"],
            "conversion_note": calc["conversion_note"],
            "kcal": calc["kcal"],
            "protein_g": calc["protein_g"],
            "carbs_g": calc["carbs_g"],
            "fat_g": calc["fat_g"],
            "nutrition_verified": calc["nutrition_verified"],
            "nutrition_source": calc["nutrition_source"],
        }

    # 2. Explicit user-supplied nutrition label values (all four required; NEVER marked USDA-verified)
    manual_values = (manual_kcal, manual_protein_g, manual_carbs_g, manual_fat_g)
    grams, note = compute_grams(quantity, unit, grams_override=grams_per_serving)
    if all(v is not None for v in manual_values):
        kcal = round(float(manual_kcal), 1)  # type: ignore[arg-type]
        protein = round(float(manual_protein_g), 2)  # type: ignore[arg-type]
        carbs = round(float(manual_carbs_g), 2)  # type: ignore[arg-type]
        fat = round(float(manual_fat_g), 2)  # type: ignore[arg-type]

        # Validate Atwater macro-energy consistency (4*P + 4*C + 9*F) with generous
        # tolerance for fiber/sugar alcohols/label rounding, while rejecting absurd typos.
        macro_kcal = (protein * 4.0) + (carbs * 4.0) + (fat * 9.0)
        if macro_kcal > 40.0 and kcal == 0.0:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=(
                    f"Entered calories (0 kcal) conflict with macronutrients "
                    f"(estimated ~{round(macro_kcal)} kcal from 4P+4C+9F)."
                ),
            )
        if macro_kcal > 0.0:
            diff = abs(kcal - macro_kcal)
            if diff > max(120.0, macro_kcal * 0.65):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail=(
                        f"Entered calories ({kcal} kcal) appear inconsistent with macros "
                        f"(estimated ~{round(macro_kcal)} kcal from 4P+4C+9F). Please verify the label."
                    ),
                )
        if grams is not None and unit in {"g", "kg", "oz", "lb"}:
            macro_mass = protein + carbs + fat
            if macro_mass > (grams * 1.15) + 1.0:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail=(
                        f"Combined macros ({round(macro_mass, 1)} g) exceed the entered food weight "
                        f"({round(grams, 1)} g). Please verify quantity and label values."
                    ),
                )

        label_note = (
            "User-provided nutrition label — NOT independently verified by USDA or a trainer."
        )
        combined_note = f"{note}; {label_note}" if grams is not None else label_note
        return {
            "food_name": food_name.strip(),
            "usda_fdc_id": None,
            "grams_equivalent": grams,
            "conversion_note": combined_note,
            "kcal": kcal,
            "protein_g": protein,
            "carbs_g": carbs,
            "fat_g": fat,
            "nutrition_verified": False,
            "nutrition_source": "manual_label",
        }

    if any(v is not None for v in manual_values):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                "For manual label entries, provide all four values (kcal, protein_g, carbs_g, fat_g) "
                "or leave all blank to log as unverified."
            ),
        )

    # 3. Unidentified custom food: NEVER invent nutrition values!
    return {
        "food_name": food_name.strip(),
        "usda_fdc_id": None,
        "grams_equivalent": grams,
        "conversion_note": (
            "Unmatched custom food — nutrition values left blank rather than estimated. "
            "Select a USDA food item or enter label values."
        ),
        "kcal": None,
        "protein_g": None,
        "carbs_g": None,
        "fat_g": None,
        "nutrition_verified": False,
        "nutrition_source": "unverified",
    }


@router.get("/food-logs", response_model=list[FoodLogResponse])
def list_food_logs(
    log_date: Optional[date] = Query(default=None, alias="date"),
    current_user: User = Depends(require_client),
    db: Session = Depends(get_db),
):
    stmt = select(FoodLog).where(FoodLog.client_id == current_user.id)
    if log_date is not None:
        stmt = stmt.where(FoodLog.log_date == log_date)
    stmt = stmt.order_by(FoodLog.log_date.desc(), FoodLog.consumed_at.asc(), FoodLog.id.asc())
    return [serialize_food_log(row) for row in db.scalars(stmt).all()]


@router.post("/food-logs", response_model=FoodLogResponse, status_code=status.HTTP_201_CREATED)
def create_food_log(
    payload: FoodLogCreate,
    current_user: User = Depends(require_client),
    db: Session = Depends(get_db),
):
    resolved = _resolve_nutrition(
        usda_fdc_id=payload.usda_fdc_id,
        food_name=payload.food_name,
        quantity=payload.quantity,
        unit=payload.unit,
        grams_per_serving=payload.grams_per_serving,
        manual_kcal=payload.manual_kcal,
        manual_protein_g=payload.manual_protein_g,
        manual_carbs_g=payload.manual_carbs_g,
        manual_fat_g=payload.manual_fat_g,
    )

    consumed_at = payload.consumed_at or datetime.now(timezone.utc)
    if consumed_at.tzinfo is None:
        consumed_at = consumed_at.replace(tzinfo=timezone.utc)

    entry = FoodLog(
        client_id=current_user.id,
        food_name=resolved["food_name"],
        usda_fdc_id=resolved["usda_fdc_id"],
        quantity=payload.quantity,
        unit=payload.unit,
        grams_equivalent=resolved["grams_equivalent"],
        conversion_note=resolved["conversion_note"],
        meal_type=payload.meal_type,
        log_date=payload.log_date,
        consumed_at=consumed_at,
        kcal=resolved["kcal"],
        protein_g=resolved["protein_g"],
        carbs_g=resolved["carbs_g"],
        fat_g=resolved["fat_g"],
        nutrition_verified=resolved["nutrition_verified"],
        nutrition_source=resolved["nutrition_source"],
        notes=payload.notes.strip() if payload.notes else None,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return serialize_food_log(entry)


@router.put("/food-logs/{log_id}", response_model=FoodLogResponse)
def update_food_log(
    log_id: int,
    payload: FoodLogUpdate,
    current_user: User = Depends(require_client),
    db: Session = Depends(get_db),
):
    entry = db.get(FoodLog, log_id)
    if not entry:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Food log entry not found")
    if entry.client_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot edit another client's food log entry",
        )

    new_name = payload.food_name if payload.food_name is not None else entry.food_name
    new_fdc = payload.usda_fdc_id if payload.usda_fdc_id is not None else entry.usda_fdc_id
    new_qty = payload.quantity if payload.quantity is not None else entry.quantity
    new_unit = payload.unit if payload.unit is not None else entry.unit

    # Recompute nutrition cleanly if source, quantity, unit, or manual values changed
    manual_touched = any(
        getattr(payload, k) is not None
        for k in ("manual_kcal", "manual_protein_g", "manual_carbs_g", "manual_fat_g")
    )
    if (
        payload.usda_fdc_id is not None
        or payload.quantity is not None
        or payload.unit is not None
        or payload.grams_per_serving is not None
        or manual_touched
    ):
        # If updating an existing manual label without touching manual fields, preserve existing values
        # AND keep the unverified manual-label disclosure in conversion_note.
        if not new_fdc and not manual_touched and entry.nutrition_source == "manual_label":
            grams, note = compute_grams(new_qty, new_unit, grams_override=payload.grams_per_serving)
            label_note = (
                "User-provided nutrition label — NOT independently verified by USDA or a trainer."
            )
            entry.grams_equivalent = grams
            entry.conversion_note = f"{note}; {label_note}" if grams is not None else label_note
            entry.nutrition_verified = False
            entry.nutrition_source = "manual_label"
        else:
            resolved = _resolve_nutrition(
                usda_fdc_id=new_fdc if not manual_touched else None,
                food_name=new_name,
                quantity=new_qty,
                unit=new_unit,
                grams_per_serving=payload.grams_per_serving,
                manual_kcal=payload.manual_kcal,
                manual_protein_g=payload.manual_protein_g,
                manual_carbs_g=payload.manual_carbs_g,
                manual_fat_g=payload.manual_fat_g,
            )
            entry.usda_fdc_id = resolved["usda_fdc_id"]
            entry.grams_equivalent = resolved["grams_equivalent"]
            entry.conversion_note = resolved["conversion_note"]
            entry.kcal = resolved["kcal"]
            entry.protein_g = resolved["protein_g"]
            entry.carbs_g = resolved["carbs_g"]
            entry.fat_g = resolved["fat_g"]
            entry.nutrition_verified = resolved["nutrition_verified"]
            entry.nutrition_source = resolved["nutrition_source"]

    entry.food_name = new_name.strip()
    entry.quantity = new_qty
    entry.unit = new_unit
    if payload.meal_type is not None:
        entry.meal_type = payload.meal_type
    if payload.log_date is not None:
        entry.log_date = payload.log_date
    if payload.consumed_at is not None:
        ts = payload.consumed_at
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        entry.consumed_at = ts
    if payload.notes is not None:
        entry.notes = payload.notes.strip() or None

    db.commit()
    db.refresh(entry)
    return serialize_food_log(entry)


@router.delete("/food-logs/{log_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_food_log(
    log_id: int,
    current_user: User = Depends(require_client),
    db: Session = Depends(get_db),
):
    entry = db.get(FoodLog, log_id)
    if not entry:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Food log entry not found")
    if entry.client_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot delete another client's food log entry",
        )
    db.delete(entry)
    db.commit()
    return None


@router.get("/nutrition/summary")
def get_my_nutrition_summary(
    target_date: Optional[date] = Query(default=None, alias="date"),
    current_user: User = Depends(require_client),
    db: Session = Depends(get_db),
):
    return build_nutrition_summary(db, current_user.id, target_date or date.today())
