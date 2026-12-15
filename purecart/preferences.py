"""Dietary preference filters for PureCart.

Heuristics based on ingredients, category, and item type because the
Open Food Facts extract does not carry reliable allergen or diet tags.
"""

import re
from typing import Iterable

# Common gluten sources (case-insensitive word boundaries)
_GLUTEN = re.compile(
    r"\b(wheat|barley|rye|malt|gluten|semolina|spelt|kamut|farro|bulgur|couscous|seitan)\b",
    re.I,
)
# Dairy (excluding plant-based)
_DAIRY = re.compile(
    r"\b(milk|cheese|yogurt|yoghurt|whey|casein|butter|cream|lactose|ghee)\b",
    re.I,
)
# Nuts and peanuts
_NUTS = re.compile(
    r"\b(peanut|almond|cashew|walnut|pecan|hazelnut|pistachio|macadamia|brazil nut|pine nut|nut)\b",
    re.I,
)

DIET_OPTIONS = [
    "vegan",
    "vegetarian",
    "gluten_free",
    "dairy_free",
    "nut_free",
    "low_sugar",
    "high_protein",
]

DIET_LABELS = {
    "vegan": "Vegan",
    "vegetarian": "Vegetarian",
    "gluten_free": "Gluten-free",
    "dairy_free": "Dairy-free",
    "nut_free": "Nut-free",
    "low_sugar": "Low sugar",
    "high_protein": "High protein",
}


def matches_preferences(product, preferences: Iterable[str]) -> bool:
    """Return True if the product is compatible with the selected preferences."""
    prefs = set(preferences or [])
    if not prefs:
        return True

    blob = f"{product.name} {product.ingredients} {product.category}".lower()

    if "vegan" in prefs:
        if product.is_meat:
            return False
        if product.item_type == "dairy" and "plant" not in product.category.lower():
            return False
        if re.search(r"\b(honey|eggs?|egg)\b", blob):
            return False

    if "vegetarian" in prefs and "vegan" not in prefs:
        if product.is_meat:
            return False

    if "gluten_free" in prefs:
        # Skip obvious gluten-heavy categories unless ingredients look clean
        if product.category.lower() in {
            "bread",
            "pasta",
            "breakfast cereal",
            "granola & muesli",
            "crackers",
            "crackers & cookies",
            "pretzels",
            "frozen pizza",
        }:
            if _GLUTEN.search(blob):
                return False
        elif _GLUTEN.search(blob):
            return False

    if "dairy_free" in prefs:
        if product.item_type == "dairy" and "plant" not in product.category.lower():
            return False
        if _DAIRY.search(blob) and "plant" not in blob and "vegan" not in blob:
            return False

    if "nut_free" in prefs:
        if _NUTS.search(blob):
            return False

    if "low_sugar" in prefs:
        # Prefer products with low added/total sugar
        if product.added_sugars_100g is not None and product.added_sugars_100g > 5:
            return False
        if product.sugars_100g is not None and product.sugars_100g > 12 and product.item_type not in {"produce", "fruit"}:
            return False

    if "high_protein" in prefs:
        # Bias toward protein foods; do not hard-exclude others but this is used as a soft filter in search
        # Hard filter only if we know it's low protein and not a protein category
        if product.item_type not in {"protein", "meal"} and product.group not in {"proteins"}:
            # Allow if macros show decent protein, but since many lack facts, keep soft
            pass

    return True


def preference_summary(preferences: Iterable[str]) -> str:
    prefs = [DIET_LABELS.get(p, p) for p in preferences if p in DIET_LABELS]
    if not prefs:
        return ""
    return ", ".join(prefs)
