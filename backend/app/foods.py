"""USDA FoodData Central SR Legacy search and AI/ML catalogue browsing endpoints."""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from .aiml_bridge import get_catalogue, screen_catalogue
from .auth import get_current_user
from .database import get_db
from .models import Allergy, User
from .services import get_or_create_profile
from .usda_service import get_food_by_fdc_id, get_usda_food_count, list_units, search_usda_foods

router = APIRouter(prefix="/foods", tags=["Foods & Catalogue"])


@router.get("/units")
def get_measurement_units():
    """Return documented unit-to-gram conversion factors."""
    return {"units": list_units()}


@router.get("/search")
def search_foods(
    q: str = Query(default="", max_length=120),
    limit: int = Query(default=25, ge=1, le=100),
    current_user: User = Depends(get_current_user),
):
    """Search the 7,793 offline USDA FoodData Central SR Legacy (April 2018) foods."""
    results = search_usda_foods(q, limit=limit)
    return {
        "query": q,
        "dataset": "USDA-SR-Legacy-2018-04",
        "total_dataset_foods": get_usda_food_count(),
        "results": results,
    }


@router.get("/usda/{fdc_id}")
def get_usda_food(
    fdc_id: str,
    current_user: User = Depends(get_current_user),
):
    food = get_food_by_fdc_id(fdc_id)
    if not food:
        raise HTTPException(status_code=404, detail="USDA food entry not found")
    return food


@router.get("/catalogue")
def get_engine_catalogue(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return the 19 mapped ingredients and 17 meal templates screened with the user's allergies."""
    cat = get_catalogue()
    allergy_keys: list[str] = []
    diet = "omnivore"

    if current_user.role == "client":
        profile = get_or_create_profile(db, current_user.id)
        diet = profile.diet
        allergies = db.scalars(select(Allergy).where(Allergy.client_id == current_user.id)).all()
        allergy_keys = sorted({a.allergen_key for a in allergies})

    eligible, excluded = screen_catalogue(cat, {"diet": diet, "allergies": allergy_keys})

    ingredients = []
    for iid, info in sorted(cat["ingredients"].items()):
        flagged_contains = [k for k, v in info["allergens"].items() if v == "contains"]
        has_unknown = any(info["allergens"].get(k) != "absent" for k in allergy_keys)
        if any(k in flagged_contains for k in allergy_keys):
            safety = "Avoid"
        elif allergy_keys and has_unknown:
            safety = "Caution"
        else:
            safety = "Unverified" if not allergy_keys else "Caution"
        # For clients with no declared allergies, label honestly as identity-only (no allergen certification)
        ingredients.append({
            "id": iid,
            "name": info["name"],
            "diet": info["diet"],
            "source_id": info["source_id"],
            "evidence_id": info["evidence_id"],
            "per_100g": info["per_100g"],
            "known_contains": flagged_contains,
            "safety": safety,
        })

    meals = []
    for mid, meal in sorted(cat["meals"].items()):
        issues = excluded.get(mid, [])
        is_eligible = mid in eligible
        meals.append({
            "id": mid,
            "name": meal["name"],
            "slot": meal["slot"],
            "group": meal["group"],
            "tags": meal["tags"],
            "grams": meal["grams"],
            "eligible": is_eligible,
            "issues": issues,
            "nutrients": eligible[mid]["display"]["nutrients"] if is_eligible else None,
        })

    total_usda = get_usda_food_count()
    eligible_count = sum(1 for m in meals if m["eligible"])
    return {
        "version": cat["version"],
        "total_usda_foods": total_usda,
        "screened_for_diet": diet,
        "screened_for_allergies": allergy_keys,
        "coverage": {
            "daily_logging_dataset": {
                "name": "USDA-SR-Legacy-2018-04",
                "count": total_usda,
                "recommendation_eligible": False,
                "purpose": "Daily food logging and macro calculation only (not allergen-verified or used directly by the meal planner).",
            },
            "recommendation_engine": {
                "mapped_ingredients_count": len(ingredients),
                "meal_templates_count": len(meals),
                "eligible_templates_count": eligible_count,
                "blocked_templates_count": len(meals) - eligible_count,
                "recommendation_eligible": True,
                "purpose": "Curated fixed catalogue screened for diet and declared allergies before generating draft meal plans.",
            },
        },
        "ingredients": ingredients,
        "meals": meals,
        "note": (
            "Daily food logging uses all 7,793 offline USDA FoodData Central SR Legacy (April 2018) entries. "
            "AI/ML meal planning only uses the 19 mapped ingredients and 17 fixed meal templates. "
            "Identity-only records flag known allergens (contains) and mark all other allergen "
            "states as unknown — never as verified allergen-free."
        ),
    }
