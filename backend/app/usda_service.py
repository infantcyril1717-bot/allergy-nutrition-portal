"""Offline USDA FoodData Central SR Legacy (April 2018) lookup and nutrition calculator.

All nutrient values are loaded verbatim from the teammate's bundled usda_sr_legacy.csv
(7,793 foods, per 100 g). No nutritional values are invented for unidentified foods.
"""
import csv
from functools import lru_cache
import re
from typing import Optional

from .aiml_bridge import get_usda_csv_path

# Documented gram conversion table.
# Mass units are exact; volume units use standard water-equivalent kitchen approximations
# and are clearly labeled so users and trainers know whether a conversion is approximate.
UNIT_DEFINITIONS = {
    "g": {"label": "grams (g)", "grams": 1.0, "exact": True, "note": "Exact mass conversion"},
    "kg": {"label": "kilograms (kg)", "grams": 1000.0, "exact": True, "note": "Exact mass conversion"},
    "oz": {"label": "ounces (oz)", "grams": 28.3495, "exact": True, "note": "Exact avoirdupois ounce (28.3495 g)"},
    "lb": {"label": "pounds (lb)", "grams": 453.592, "exact": True, "note": "Exact pound (453.592 g)"},
    "ml": {
        "label": "milliliters (ml)",
        "grams": 1.0,
        "exact": False,
        "note": "Approximate water-equivalent density (1 ml ≈ 1 g); use grams for solids",
    },
    "tsp": {
        "label": "teaspoon (tsp)",
        "grams": 5.0,
        "exact": False,
        "note": "Approximate kitchen measure (1 tsp ≈ 5 g water-equivalent)",
    },
    "tbsp": {
        "label": "tablespoon (tbsp)",
        "grams": 15.0,
        "exact": False,
        "note": "Approximate kitchen measure (1 tbsp ≈ 15 g water-equivalent)",
    },
    "cup": {
        "label": "cup",
        "grams": 240.0,
        "exact": False,
        "note": "Approximate kitchen measure (1 cup ≈ 240 g water-equivalent); weigh solids for accuracy",
    },
    "serving": {
        "label": "serving",
        "grams": None,
        "exact": False,
        "note": "Requires explicit grams per serving to calculate USDA nutrition without guessing",
    },
}

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


@lru_cache(maxsize=1)
def _load_usda_index() -> tuple[dict[str, dict], list[tuple[dict, str, set[str]]]]:
    path = get_usda_csv_path()
    by_id: dict[str, dict] = {}
    search_rows: list[tuple[dict, str, set[str]]] = []

    with path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        for raw in reader:
            fdc_id = str(raw["fdc_id"]).strip()
            desc = str(raw["description"]).strip()
            item = {
                "fdc_id": fdc_id,
                "source_id": f"FDC:{fdc_id}",
                "description": desc,
                "per_100g": {
                    "kcal": float(raw["kcal"]),
                    "protein_g": float(raw["protein_g"]),
                    "carbs_g": float(raw["carbs_g"]),
                    "fat_g": float(raw["fat_g"]),
                },
            }
            by_id[fdc_id] = item
            desc_lower = desc.lower()
            search_rows.append((item, desc_lower, set(_tokenize(desc_lower))))

    return by_id, search_rows


def get_usda_food_count() -> int:
    by_id, _ = _load_usda_index()
    return len(by_id)


def get_food_by_fdc_id(fdc_id: str) -> Optional[dict]:
    if not fdc_id:
        return None
    cleaned = str(fdc_id).strip().upper().removeprefix("FDC:")
    by_id, _ = _load_usda_index()
    return by_id.get(cleaned)


def search_usda_foods(query: str, limit: int = 25) -> list[dict]:
    """Search the 7,793 offline USDA SR Legacy foods by description or FDC ID."""
    q = (query or "").strip().lower()
    limit = max(1, min(int(limit), 100))
    by_id, search_rows = _load_usda_index()

    if not q:
        # Return curated everyday staple FDC IDs when query is empty
        staples = [
            "173904",  # Oats
            "173944",  # Banana
            "171688",  # Apple
            "168878",  # Cooked rice
            "172421",  # Cooked lentils
            "173757",  # Cooked chickpeas
            "170394",  # Boiled carrots
            "171413",  # Olive oil
            "168871",  # Cooked millet
            "171284",  # Plain yogurt / curd
            "172179",  # Cottage cheese
            "172430",  # Peanuts
            "172475",  # Tofu
            "172689",  # Wheat bread
            "173424",  # Boiled egg
            "171477",  # Roasted chicken breast
            "170189",  # Tahini
            "171697",  # Fresh apricots
        ]
        return [by_id[fid] for fid in staples if fid in by_id][:limit]

    clean_id = q.removeprefix("fdc:").strip()
    if clean_id.isdigit() and clean_id in by_id:
        return [by_id[clean_id]]

    tokens = _tokenize(q)
    if not tokens:
        return []

    scored: list[tuple[tuple[int, int, int, int, int], dict]] = []
    for item, desc_lower, desc_tokens in search_rows:
        # Every query token must match as substring of description or token prefix
        if not all(t in desc_lower for t in tokens):
            continue
        exact_word_hits = sum(1 for t in tokens if t in desc_tokens)
        # Match singular/plural prefix on the primary food name before the first comma
        primary = desc_lower.split(",", 1)[0].strip()
        primary_tokens = set(_tokenize(primary))
        primary_match = 0 if all(any(pt.startswith(t) for pt in primary_tokens) for t in tokens) else 1
        starts_bonus = 0 if primary.startswith(q) else 1
        token_bonus = 0 if exact_word_hits == len(tokens) else 1
        staple_penalty = 0 if any(w in desc_lower for w in ("raw", "cooked", "boiled", "roasted", "dry")) else 1
        if any(w in desc_lower for w in ("dehydrated", "powder", "babyfood", "candies", "fast foods", "infant")):
            staple_penalty += 2
        scored.append(((primary_match, starts_bonus, token_bonus, staple_penalty, len(desc_lower)), item))

    scored.sort(key=lambda pair: pair[0])
    return [item for _, item in scored[:limit]]


def compute_grams(quantity: float, unit: str, grams_override: Optional[float] = None) -> tuple[Optional[float], str]:
    """Convert quantity + unit to grams using documented conversion factors."""
    unit_key = unit.lower().strip()
    defn = UNIT_DEFINITIONS.get(unit_key)
    if defn is None:
        return None, f"Unsupported unit: {unit}"

    if unit_key == "serving":
        if grams_override is not None and grams_override > 0:
            grams = round(float(quantity) * float(grams_override), 2)
            return grams, f"User-supplied {grams_override} g per serving"
        return None, defn["note"]

    factor = defn["grams"]
    return round(float(quantity) * factor, 2), defn["note"]


def calculate_usda_nutrition(
    fdc_id: str,
    quantity: float,
    unit: str,
    grams_override: Optional[float] = None,
) -> dict:
    """Calculate macros strictly from USDA SR Legacy per-100g values."""
    food = get_food_by_fdc_id(fdc_id)
    if not food:
        return {
            "found": False,
            "nutrition_verified": False,
            "nutrition_source": "unverified",
            "grams_equivalent": None,
            "conversion_note": "Food not found in USDA SR Legacy catalogue; nutrition values not estimated.",
            "kcal": None,
            "protein_g": None,
            "carbs_g": None,
            "fat_g": None,
        }

    grams, note = compute_grams(quantity, unit, grams_override=grams_override)
    if grams is None or grams <= 0:
        return {
            "found": True,
            "food": food,
            "nutrition_verified": False,
            "nutrition_source": "unverified",
            "grams_equivalent": None,
            "conversion_note": note,
            "kcal": None,
            "protein_g": None,
            "carbs_g": None,
            "fat_g": None,
        }

    factor = grams / 100.0
    per100 = food["per_100g"]
    return {
        "found": True,
        "food": food,
        "nutrition_verified": True,
        "nutrition_source": "usda_sr_legacy_2018_04",
        "grams_equivalent": round(grams, 2),
        "conversion_note": note,
        "kcal": round(per100["kcal"] * factor, 1),
        "protein_g": round(per100["protein_g"] * factor, 2),
        "carbs_g": round(per100["carbs_g"] * factor, 2),
        "fat_g": round(per100["fat_g"] * factor, 2),
    }


def list_units() -> list[dict]:
    return [
        {"unit": key, "label": info["label"], "grams": info["grams"], "exact": info["exact"], "note": info["note"]}
        for key, info in UNIT_DEFINITIONS.items()
    ]
