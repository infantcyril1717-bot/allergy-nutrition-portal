"""Bridge to the teammate's unmodified AI/ML nutrition engine (AIML_Nutrition_Project)."""
from functools import lru_cache
import os
from pathlib import Path
import sys

BACKEND_ROOT = Path(__file__).resolve().parents[1]
VENDOR_ROOT = BACKEND_ROOT / "vendor"


def _resolve_aiml_root() -> Path:
    configured = os.getenv("AIML_REPO_PATH", "").strip()
    if configured:
        candidate = Path(configured).expanduser().resolve()
        if (candidate / "aiml" / "__init__.py").is_file():
            return candidate
        raise RuntimeError(f"AIML_REPO_PATH does not contain aiml package: {candidate}")
    if (VENDOR_ROOT / "aiml" / "__init__.py").is_file():
        return VENDOR_ROOT
    raise RuntimeError("AI/ML engine package not found in backend/vendor/aiml or AIML_REPO_PATH")


AIML_ROOT = _resolve_aiml_root()
if str(AIML_ROOT) not in sys.path:
    sys.path.insert(0, str(AIML_ROOT))

from aiml import load_catalogue, recheck_day, recommend  # noqa: E402
from aiml.schema import ALIASES, DIETS, NUTRIENTS, SLOTS, known_name  # noqa: E402
from aiml.screen import screen as screen_catalogue  # noqa: E402


@lru_cache(maxsize=1)
def get_catalogue() -> dict:
    """Load the official USDA-SR-Legacy-2018-04 engine catalogue once per process."""
    return load_catalogue()


def get_usda_csv_path() -> Path:
    return AIML_ROOT / "aiml" / "data" / "usda_sr_legacy.csv"


def get_allergen_vocabulary() -> list[dict]:
    """Return the exact closed allergen vocabulary supported by the AI/ML engine."""
    display_names = {
        "peanut": "Peanuts",
        "milk": "Milk / Dairy",
        "soy": "Soy",
        "egg": "Eggs",
        "tree_nut": "Tree Nuts",
        "sesame": "Sesame",
        "wheat": "Wheat",
        "fish": "Fish",
        "shellfish": "Shellfish",
        "mustard": "Mustard",
    }
    return [
        {
            "key": key,
            "label": display_names.get(key, key.replace("_", " ").title()),
            "aliases": list(synonyms),
        }
        for key, synonyms in ALIASES.items()
    ]


def normalize_allergen_name(raw_name: str) -> str | None:
    """Map user input to canonical engine allergen key, or None if unsupported."""
    try:
        return known_name(raw_name)
    except Exception:
        return None


def get_engine_info() -> dict:
    cat = get_catalogue()
    return {
        "engine_source": "https://github.com/ashwinr0924-cpu/AIML_Nutrition_Project",
        "engine_commit": "7ef5e79",
        "using_path": str(AIML_ROOT),
        "catalogue_version": cat.get("version"),
        "catalogue_synthetic": cat.get("synthetic"),
        "mapped_ingredients_count": len(cat.get("ingredients", {})),
        "meal_templates_count": len(cat.get("meals", {})),
        "supported_diets": list(DIETS),
        "supported_slots": list(SLOTS),
        "supported_nutrients": list(NUTRIENTS),
        "supported_allergens": [item["key"] for item in get_allergen_vocabulary()],
        "safety_limitations": [
            "USDA FoodData Central SR Legacy provides nutrient values only and cannot independently verify allergen absence or cross-contact status.",
            "Any declared allergy causes the engine to block all current meal templates (NO_ELIGIBLE_OPTION) rather than generating an unverified plan.",
            "All engine requests require adult=true and synthetic=true under contract v1.0; outputs are drafts only and always require professional trainer review.",
            "Never clear, omit, or ignore a declared allergy to generate a recommendation.",
        ],
    }


__all__ = [
    "ALIASES",
    "DIETS",
    "NUTRIENTS",
    "SLOTS",
    "get_allergen_vocabulary",
    "get_catalogue",
    "get_engine_info",
    "get_usda_csv_path",
    "normalize_allergen_name",
    "recheck_day",
    "recommend",
    "screen_catalogue",
]
