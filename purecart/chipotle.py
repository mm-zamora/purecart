"""Chipotle's US ingredient sheet, summed into an order.

The published menu gives calories and macros per ingredient, not per bowl.
https://www.chipotle.com/content/dam/chipotle/menu/nutrition/US-Nutrition-Facts-Paper-Menu-3-2025.pdf
"""

from purecart.nutrition import NutritionFacts, check_macros

SHEET_URL = (
    "https://www.chipotle.com/content/dam/chipotle/menu/nutrition/"
    "US-Nutrition-Facts-Paper-Menu-3-2025.pdf"
)

# calories, fat_g, sodium_mg, carbs_g, fiber_g, sugar_g, protein_g
# Standard portions from the March 2025 US sheet.
_INGREDIENTS = {
    "chicken": (180, 7, 310, 0, 0, 0, 32),
    "steak": (150, 6, 330, 1, 1, 0, 21),
    "carnitas": (210, 12, 450, 0, 0, 0, 23),
    "sofritas": (150, 10, 560, 9, 3, 5, 8),
    "barbacoa": (170, 7, 530, 2, 1, 0, 24),
    "rice": (210, 4, 350, 40, 1, 0, 4),
    "black beans": (130, 1.5, 210, 22, 7, 2, 8),
    "pinto beans": (130, 1.5, 210, 21, 8, 1, 8),
    "fajita": (20, 0, 150, 5, 1, 2, 1),
    "tomato salsa": (25, 0, 550, 4, 1, 1, 0),
    "corn salsa": (80, 1.5, 330, 16, 3, 4, 3),
    "cheese": (110, 8, 190, 1, 0, 0, 6),
    "sour cream": (110, 9, 30, 2, 0, 2, 2),
    "guacamole": (230, 22, 370, 8, 6, 1, 2),
    "tortilla": (320, 9, 600, 50, 3, 0, 8),
    "lettuce": (5, 0, 0, 1, 1, 0, 0),
}


def _wants(text: str, needle: str, blocked: tuple[str, ...]) -> bool:
    if needle not in text:
        return False
    return not any(phrase in text for phrase in blocked)


def portions_for(text: str) -> list[str]:
    """Ingredients a normal reading of this order would include."""
    low = f" {text.lower()} "
    picks = []
    rules = (
        ("chicken", ("chicken",), ("no chicken",)),
        ("steak", ("steak",), ()),
        ("carnitas", ("carnitas",), ()),
        ("sofritas", ("sofritas",), ()),
        ("barbacoa", ("barbacoa",), ()),
        ("rice", ("rice",), ("no rice", "skip the rice", "without the rice", "without rice")),
        ("black beans", ("black bean",), ("no bean", "without bean")),
        ("pinto beans", ("pinto",), ("no bean", "without bean")),
        ("fajita", ("fajita", "pepper", "onion"), ("no fajita", "no veggie", "no vegetable")),
        ("corn salsa", ("corn salsa", "chili-corn", "chili corn"), ()),
        ("tomato salsa", ("tomato salsa", "salsa"), ("corn salsa", "no salsa", "without salsa")),
        ("cheese", ("cheese",), ("no cheese", "without cheese", "skip the cheese")),
        ("sour cream", ("sour cream",), ("no sour cream", "without sour cream", "skip the sour")),
        ("guacamole", ("guacamole", "guac"), ("no guac", "without guac")),
        ("tortilla", ("tortilla", "burrito"), ("bowl", "salad", "no tortilla")),
        ("lettuce", ("lettuce", "romaine", "salad"), ()),
    )
    for key, needles, blocked in rules:
        if any(_wants(low, needle, blocked) for needle in needles):
            # "salsa" should not also add tomato salsa when corn salsa already matched
            if key == "tomato salsa" and "corn salsa" in picks and "tomato" not in low:
                continue
            # a bowl is not a tortilla
            if key == "tortilla" and ("bowl" in low or "salad" in low):
                continue
            picks.append(key)
    return picks


def facts_for_order(text: str) -> NutritionFacts | None:
    keys = portions_for(text)
    if not keys:
        return None
    calories = protein = carbs = fat = fiber = sugar = sodium = 0.0
    for key in keys:
        cal, fat_g, sodium_mg, carbs_g, fiber_g, sugar_g, protein_g = _INGREDIENTS[key]
        calories += cal
        fat += fat_g
        sodium += sodium_mg
        carbs += carbs_g
        fiber += fiber_g
        sugar += sugar_g
        protein += protein_g
    if check_macros(calories, protein, carbs, fat, fiber, sugar, sodium) != "ok":
        return None
    return NutritionFacts(
        serving="standard portions",
        calories=calories,
        protein_g=protein,
        carbs_g=carbs,
        fat_g=fat,
        fiber_g=fiber,
        sugar_g=sugar,
        sodium_mg=sodium,
        source="published",
        source_label="Published by Chipotle",
        source_url=SHEET_URL,
        basis="serving",
    )


def sample_orders() -> list[dict]:
    """Three realistic builds, used when the assistant returns nothing."""
    return [
        {
            "name": "Chicken bowl",
            "ingredients": "chicken, cilantro-lime white rice, black beans, fajita vegetables, tomato salsa, romaine",
            "why": "Chicken, beans, and salsa, with the rice still on the side of the calories. No cheese or sour cream.",
            "tip": "Skip the rice and ask for extra fajita vegetables.",
            "tip_ingredients": "chicken, black beans, fajita vegetables, tomato salsa, romaine",
        },
        {
            "name": "Steak salad",
            "ingredients": "steak, romaine, fajita vegetables, black beans, tomato salsa",
            "why": "The salad keeps the tortilla and the rice off the tray. Steak and beans are the protein.",
            "tip": "Ask for the salsa on the side if you want less sodium.",
            "tip_ingredients": "steak, romaine, fajita vegetables, black beans",
        },
        {
            "name": "Chicken burrito, no sour cream",
            "ingredients": "flour tortilla, cilantro-lime white rice, black beans, chicken, tomato salsa, cheese",
            "why": "The flour tortilla is the heavy piece. Leaving off the sour cream drops a little fat.",
            "tip": "Order it as a bowl to drop the tortilla.",
            "tip_ingredients": "cilantro-lime white rice, black beans, chicken, tomato salsa, cheese",
        },
    ]
