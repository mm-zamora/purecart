"""Local fast-food ingredient nutrition database.

Used to sum published macros for custom orders (especially Chipotle-style builds)
when the live web-search lookup misses.
"""

import json
import re
from functools import lru_cache
from pathlib import Path

from purecart.paths import DATA_DIR
from purecart.nutrition import NutritionFacts

_DB_PATH = DATA_DIR / "fast_food.json"


@lru_cache(maxsize=1)
def load_fast_food_db() -> dict:
    if not _DB_PATH.exists():
        return {}
    with open(_DB_PATH, encoding="utf-8") as handle:
        return json.load(handle)


def _normalize(text: str) -> str:
    return re.sub(r"[^a-z0-9 ]+", " ", (text or "").lower()).strip()


def find_chain(restaurant: str) -> dict | None:
    db = load_fast_food_db()
    low = _normalize(restaurant)
    for key, data in db.items():
        if key in low or _normalize(data.get("display_name", "")) in low:
            return data
    return None


def match_ingredients(ingredients_text: str, chain_data: dict) -> list[dict]:
    """Return matching ingredient records found in free-text ingredients."""
    if not chain_data or not ingredients_text:
        return []
    ingredients = chain_data.get("ingredients") or {}
    text = _normalize(ingredients_text)
    matched = []
    seen = set()
    # Sort longer names first so "cilantro-lime brown rice" beats "brown rice" if both match
    names = sorted(ingredients.keys(), key=len, reverse=True)
    for name in names:
        key = _normalize(name)
        if not key or key in seen:
            continue
        if key in text:
            matched.append({"name": name, **ingredients[name]})
            seen.add(key)
            # Drop the span so a shorter name inside it (brown rice vs
            # cilantro-lime brown rice) is not summed a second time.
            text = text.replace(key, " ")
    return matched


def sum_macros(
    matched: list[dict],
    *,
    source_url: str = "",
    source_label: str = "Published by chain (ingredient sum)",
) -> NutritionFacts | None:
    if not matched:
        return None
    totals = {
        "calories": 0.0,
        "protein_g": 0.0,
        "carbs_g": 0.0,
        "fat_g": 0.0,
        "fiber_g": 0.0,
        "sugar_g": 0.0,
        "sodium_mg": 0.0,
    }
    servings = []
    for item in matched:
        for key in totals:
            value = item.get(key)
            if value is not None:
                try:
                    totals[key] += float(value)
                except (TypeError, ValueError):
                    pass
        if item.get("serving"):
            servings.append(f"{item['name']} ({item['serving']})")
    serving = " + ".join(servings) if servings else "custom build"
    # Only return if we actually summed something
    if totals["calories"] <= 0:
        return None
    return NutritionFacts(
        serving=serving[:120],
        calories=totals["calories"],
        protein_g=totals["protein_g"] or None,
        carbs_g=totals["carbs_g"] or None,
        fat_g=totals["fat_g"] or None,
        fiber_g=totals["fiber_g"] or None,
        sugar_g=totals["sugar_g"] or None,
        sodium_mg=totals["sodium_mg"] or None,
        source="published",
        source_label=source_label,
        source_url=source_url,
    )
