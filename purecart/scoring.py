"""PureCart Score. Deterministic: same ingredients and numbers, same result.

The model is never asked for the score. Four pieces are weighted and rounded:

- ingredient quality and additives, 40% (35% on the fast-food rubric)
- added sugar, 20% (25% on fast food)
- processing, 20% (10% on fast food)
- macro balance for the kind of item, 20% (30% on fast food)

Certified is separate from the color. It requires 80 or above, a readable
ingredient list, and none of the additives in config.DISQUALIFIERS.
"""

from dataclasses import dataclass, field

from purecart.config import FAST_FOOD_WEIGHTS, GROCERY_WEIGHTS
from purecart.ingredients import IngredientReport, analyze_ingredients

# Added sugar, grams per 100 g, and the points that band is worth.
_SUGAR_BANDS = (
    (0.5, 100),
    (2, 90),
    (5, 76),
    (8, 60),
    (12, 44),
    (18, 28),
    (28, 14),
    (10_000, 6),
)

_NOVA_BASE = {1: 100, 2: 86, 3: 64, 4: 34}

# Starting point for the macro piece when we only know the category and sugar,
# which is the usual case for the Open Food Facts extract.
_TYPE_PRIOR = {
    "protein": 82,
    "produce": 92,
    "grain": 76,
    "dairy": 76,
    "snack": 62,
    "dessert": 44,
    "drink": 80,
    "condiment": 68,
    "fat": 86,
    "meal": 60,
    "packaged": 68,
}


@dataclass
class Nutrition:
    """Per-serving macros. Leave fields empty rather than guessing here."""

    serving: str = ""
    calories: float | None = None
    protein_g: float | None = None
    carbs_g: float | None = None
    fat_g: float | None = None
    fiber_g: float | None = None
    sugar_g: float | None = None
    sodium_mg: float | None = None
    source: str = "unavailable"  # open_food_facts, ai_estimate, mixed, unavailable


@dataclass
class ScoreBreakdown:
    total: int
    ingredients: int
    sugar: int
    processing: int
    macros: int
    certified: bool
    color: str
    disqualifiers: list[str] = field(default_factory=list)
    sugar_basis: str = ""
    macro_basis: str = ""
    confidence: str = "high"
    rubric: str = "grocery"
    report: IngredientReport = field(default_factory=IngredientReport)

    def as_dict(self) -> dict:
        return {
            "total": self.total,
            "ingredients": self.ingredients,
            "sugar": self.sugar,
            "processing": self.processing,
            "macros": self.macros,
            "certified": self.certified,
            "color": self.color,
            "disqualifiers": list(self.disqualifiers),
            "sugar_basis": self.sugar_basis,
            "macro_basis": self.macro_basis,
            "confidence": self.confidence,
            "rubric": self.rubric,
        }


def score_color(total: int) -> str:
    if total >= 80:
        return "green"
    if total >= 50:
        return "yellow"
    return "red"


def _clamp(value: float) -> int:
    return int(max(0, min(100, round(value))))


def _sugar_points_from_grams(grams: float) -> int:
    for limit, points in _SUGAR_BANDS:
        if grams <= limit:
            return points
    return 6


def _sugar_is_early(parts: list[str], terms: list[str]) -> bool:
    head = " ".join(parts[:3]).lower()
    return any(term in head for term in terms)


def _score_sugar(report: IngredientReport, added, total_sugar, item_type: str) -> tuple[int, str]:
    refined = [flag.term for flag in report.of_kind("refined")]
    less_refined = report.of_kind("less_refined")
    hfcs = any(flag.label == "high fructose corn syrup" for flag in report.of_kind("disqualifier"))

    # A zero in the added-sugar column is often wrong when the list itself
    # names sugar (Coke is the classic case). Trust the list then.
    if refined or hfcs:
        if added is not None and added >= 1 and not hfcs:
            points = _sugar_points_from_grams(added)
            basis = f"Added sugar is {added:.1f} g per 100 g, from Open Food Facts."
            return points, basis
        if hfcs:
            points = 8
        elif _sugar_is_early(report.parts, refined):
            points = 22
        else:
            points = 40
        if added is not None and added < 1:
            basis = (
                "The ingredient list includes added sugar. The added-sugar field "
                "was zero, so this part of the score follows the list."
            )
        else:
            basis = "Added sugar was read from the ingredient list. A per-100 g number was not available."
        return points, basis

    # Honey, maple, coconut sugar: if the numeric field is missing or zero,
    # don't pretend the list is unsweetened.
    if less_refined and (added is None or added < 1):
        return (
            64,
            "The sweetener is a less refined one such as honey or maple, read from the ingredient list.",
        )

    if added is not None:
        points = _sugar_points_from_grams(added)
        if added <= 0.5:
            basis = "No added sugar was listed in Open Food Facts."
        else:
            basis = f"Added sugar is {added:.1f} g per 100 g, from Open Food Facts."
        return points, basis

    if total_sugar is not None and item_type == "drink" and total_sugar > 4:
        points = _sugar_points_from_grams(total_sugar)
        return points, (
            f"Total sugar is {total_sugar:.1f} g per 100 g, from Open Food Facts. "
            "Added sugar was not listed separately."
        )

    if report.of_kind("natural") and not refined:
        return 88, "The sugar here looks like it comes from the food itself, not from an added sweetener."

    if total_sugar is None:
        return 86, "No sugar number was available, and the ingredient list did not name an added sweetener."
    return 100, "No added sugar showed up in the ingredient list."


def _score_ingredients(report: IngredientReport) -> int:
    score = 100.0
    score -= 34 * len(report.of_kind("disqualifier"))
    score -= 8 * len(report.of_kind("marker"))
    score -= 3 * len(report.of_kind("light_marker"))
    score -= 12 * len(report.of_kind("artificial"))
    score -= min(9, 3 * len(report.of_kind("alternative")))
    extra = max(0, report.ingredient_count - 6)
    score -= min(16, extra * 2)
    return _clamp(score)


def _score_processing(report: IngredientReport, nova_group, rubric: str) -> int:
    heavy = len(report.of_kind("marker"))
    blocked = len(report.of_kind("disqualifier"))
    if nova_group in _NOVA_BASE:
        score = float(_NOVA_BASE[nova_group])
    elif report.ingredient_count <= 3 and heavy == 0 and blocked == 0:
        score = 90
    elif heavy or blocked:
        score = 48 if rubric == "grocery" else 64
    else:
        score = 72

    marker_penalty = 5 if rubric == "grocery" else 3
    score -= min(24 if rubric == "grocery" else 12, marker_penalty * heavy)
    score -= min(20, 8 * blocked)
    return _clamp(score)


def _has_serving_macros(nutrition: Nutrition | None) -> bool:
    if nutrition is None or nutrition.calories is None:
        return False
    # A calorie count with nothing else is too thin to call a macro balance.
    others = [nutrition.protein_g, nutrition.carbs_g, nutrition.fat_g]
    return any(value is not None for value in others)


def _score_macros_from_serving(item_type: str, nutrition: Nutrition) -> int:
    protein = nutrition.protein_g or 0
    sugar = nutrition.sugar_g or 0
    sodium = nutrition.sodium_mg or 0
    fiber = nutrition.fiber_g or 0
    calories = nutrition.calories or 0

    if item_type == "drink":
        score = 92 - min(72, sugar * 5) - min(12, sodium / 50)
        return _clamp(score)
    if item_type == "fat":
        # Fat is the point of an oil. Sugar and additives are handled elsewhere.
        return _clamp(88 - min(24, sugar * 2))

    score = float(_TYPE_PRIOR.get(item_type, 68))
    if calories > 0 and item_type in {"protein", "meal", "dairy"}:
        per_100 = protein / calories * 100
        score += min(14, per_100 * 1.1)
    elif item_type == "snack":
        score += min(8, protein * 0.35)
    score += min(8, fiber * 1.4)
    score -= min(28, sugar * 1.5)

    if item_type == "meal":
        budget = 900
    elif item_type in {"condiment", "pantry"}:
        budget = 550
    else:
        budget = 280
    if sodium > budget:
        score -= min(22, (sodium - budget) / 45)
    return _clamp(score)


def _score_macros_from_category(item_type: str, sugars_100g) -> tuple[int, str]:
    score = float(_TYPE_PRIOR.get(item_type, 68))
    if sugars_100g is None:
        return _clamp(score - 4), (
            "Macro balance uses the kind of food only. "
            "Calories, protein, fat, and sodium are not in this dataset."
        )

    if item_type == "drink":
        score -= min(50, sugars_100g * 3.2)
    elif item_type == "dairy" and sugars_100g <= 6:
        pass  # lactose in plain milk or yogurt
    elif sugars_100g <= 2:
        score += 4
    elif item_type == "produce" and sugars_100g <= 10:
        score += 2
    elif sugars_100g >= 30:
        score -= 28
    elif sugars_100g >= 15:
        score -= 16
    elif sugars_100g >= 8:
        score -= 8

    return _clamp(score), (
        "Macro balance uses the food category and sugars per 100 g from Open Food Facts. "
        "Calories, protein, fat, fiber, and sodium are not in this dataset."
    )


def score_product(
    ingredients: str,
    *,
    nova_group: int | None = None,
    sugars_100g: float | None = None,
    added_sugars_100g: float | None = None,
    nutrition: Nutrition | None = None,
    item_type: str = "packaged",
    category: str = "",
    name: str = "",
    rubric: str = "grocery",
    reliable: bool = True,
    is_meat: bool | None = None,
) -> ScoreBreakdown:
    """Score one product. `rubric` is `grocery` or `fast_food`."""
    if rubric not in {"grocery", "fast_food"}:
        raise ValueError(f"unknown rubric: {rubric}")

    try:
        nova = int(nova_group) if nova_group is not None and str(nova_group) != "" else None
    except (TypeError, ValueError):
        nova = None
    if nova not in _NOVA_BASE:
        nova = None

    report = analyze_ingredients(
        ingredients, name=name, category=category, is_meat=is_meat
    )
    if report.ingredient_count == 0:
        return ScoreBreakdown(
            total=0,
            ingredients=0,
            sugar=0,
            processing=0,
            macros=0,
            certified=False,
            color="red",
            sugar_basis="No ingredient list was provided.",
            macro_basis="No ingredient list was provided.",
            confidence="low",
            rubric=rubric,
            report=report,
        )
    ingredient_points = _score_ingredients(report)
    sugar_points, sugar_basis = _score_sugar(
        report, added_sugars_100g, sugars_100g, item_type
    )
    processing_points = _score_processing(report, nova, rubric)

    if _has_serving_macros(nutrition):
        macro_points = _score_macros_from_serving(item_type, nutrition)
        source = nutrition.source if nutrition else "ai_estimate"
        if source in {"ai_estimate", "estimate"}:
            macro_basis = "Macro balance uses per-serving numbers estimated by the assistant, not a label."
        elif source == "open_food_facts":
            macro_basis = "Macro balance uses nutrition from Open Food Facts."
        elif source == "published":
            macro_basis = "Macro balance uses the chain's published nutrition."
        else:
            macro_basis = "Macro balance uses the per-serving numbers attached to this item."
    else:
        macro_points, macro_basis = _score_macros_from_category(item_type, sugars_100g)

    weights = FAST_FOOD_WEIGHTS if rubric == "fast_food" else GROCERY_WEIGHTS
    total = _clamp(
        weights["ingredients"] * ingredient_points
        + weights["sugar"] * sugar_points
        + weights["processing"] * processing_points
        + weights["macros"] * macro_points
    )
    disqualifiers = report.disqualifiers
    certified = total >= 80 and not disqualifiers and reliable

    if not reliable:
        confidence = "low"
    elif nutrition is not None and nutrition.source == "ai_estimate" and not ingredients:
        confidence = "low"
    elif rubric == "fast_food":
        confidence = "medium"
    else:
        confidence = "high"

    return ScoreBreakdown(
        total=total,
        ingredients=ingredient_points,
        sugar=sugar_points,
        processing=processing_points,
        macros=macro_points,
        certified=certified,
        color=score_color(total),
        disqualifiers=disqualifiers,
        sugar_basis=sugar_basis,
        macro_basis=macro_basis,
        confidence=confidence,
        rubric=rubric,
        report=report,
    )
