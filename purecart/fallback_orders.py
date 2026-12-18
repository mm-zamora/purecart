"""Orders we can show without calling Grok.

Chains that are in data/fast_food.json are summed from that local database.
The other chains in the fallback list are typical orders with estimated
calories, so the page still has something to show when Grok is unavailable.
"""

import re

from purecart.cart import card_from_estimate, clean_macros, view_from_facts
from purecart.fast_food_db import find_chain, match_ingredients, sum_macros
from purecart.schemas import FastFoodResult

FALLBACK_CHAINS = (
    "Chipotle",
    "McDonald's",
    "Chick-fil-A",
    "Wendy's",
    "Burger King",
    "Taco Bell",
    "Subway",
    "Starbucks",
    "Panera",
    "Dunkin'",
)

# Folded name -> display name. Longer keys are listed first.
_ALIASES = (
    ("chickfila", "Chick-fil-A"),
    ("mcdonalds", "McDonald's"),
    ("mcdonald", "McDonald's"),
    ("burgerking", "Burger King"),
    ("chipotle", "Chipotle"),
    ("starbucks", "Starbucks"),
    ("tacobell", "Taco Bell"),
    ("wendys", "Wendy's"),
    ("wendy", "Wendy's"),
    ("subway", "Subway"),
    ("panera", "Panera"),
    ("dunkin", "Dunkin'"),
    ("bigmac", "McDonald's"),
)

# Ingredient text uses names from data/fast_food.json so the sum is published.
_DB_ORDERS = {
    "Chipotle": [
        {
            "name": "Chicken bowl",
            "ingredients": "chicken, cilantro-lime white rice, black beans, fajita vegetables, fresh tomato salsa, romaine lettuce",
            "why": "Chicken, beans, and salsa, with the rice still on the side of the calories. No cheese or sour cream.",
            "tip": "Skip the rice and ask for extra fajita vegetables.",
            "tip_ingredients": "chicken, black beans, fajita vegetables, fresh tomato salsa, romaine lettuce",
        },
        {
            "name": "Steak salad",
            "ingredients": "steak, romaine lettuce, fajita vegetables, black beans, fresh tomato salsa",
            "why": "The salad keeps the tortilla and the rice off the tray. Steak and beans are the protein.",
            "tip": "Ask for the salsa on the side if you want less sodium.",
            "tip_ingredients": "steak, romaine lettuce, fajita vegetables, black beans",
        },
        {
            "name": "Chicken burrito, no sour cream",
            "ingredients": "flour tortilla, cilantro-lime white rice, black beans, chicken, fresh tomato salsa, cheese",
            "why": "The flour tortilla is the heavy piece. Leaving off the sour cream drops a little fat.",
            "tip": "Order it as a bowl to drop the tortilla.",
            "tip_ingredients": "cilantro-lime white rice, black beans, chicken, fresh tomato salsa, cheese",
        },
    ],
    "McDonald's": [
        {
            "name": "Cheeseburger",
            "ingredients": "cheeseburger",
            "why": "The cheeseburger is the plain version of the menu. No special sauce.",
            "tip": "Order it without cheese if you want it lighter.",
            "tip_ingredients": "cheeseburger",
        },
        {
            "name": "Chicken McNuggets",
            "ingredients": "chicken mcnuggets",
            "why": "A 10-piece of nuggets, without fries on the side.",
            "tip": "",
            "tip_ingredients": "",
        },
        {
            "name": "Big Mac",
            "ingredients": "big mac",
            "why": "Two patties and the sauce make this the heavier burger. The cheeseburger is the lighter swap.",
            "tip": "Order a cheeseburger instead of the Big Mac.",
            "tip_ingredients": "cheeseburger",
        },
    ],
    "Chick-fil-A": [
        {
            "name": "Grilled Nuggets",
            "ingredients": "grilled nuggets",
            "why": "Eight grilled nuggets are just chicken. No breading.",
            "tip": "",
            "tip_ingredients": "",
        },
        {
            "name": "Grilled Chicken Sandwich",
            "ingredients": "grilled chicken sandwich",
            "why": "Grilled chicken on a bun. The breaded sandwich is the heavier order.",
            "tip": "",
            "tip_ingredients": "",
        },
        {
            "name": "Chick-fil-A Chicken Sandwich",
            "ingredients": "chick-fil-a chicken sandwich",
            "why": "The original sandwich. Grilled nuggets are the lighter swap.",
            "tip": "Order grilled nuggets instead.",
            "tip_ingredients": "grilled nuggets",
        },
    ],
    "Wendy's": [
        {
            "name": "Grilled Chicken Sandwich",
            "ingredients": "grilled chicken sandwich",
            "why": "Grilled chicken instead of the breaded sandwich.",
            "tip": "",
            "tip_ingredients": "",
        },
        {
            "name": "Crispy Chicken Sandwich",
            "ingredients": "crispy chicken sandwich",
            "why": "The smaller crispy sandwich. The grilled sandwich is the lighter order.",
            "tip": "Order the grilled chicken sandwich instead.",
            "tip_ingredients": "grilled chicken sandwich",
        },
        {
            "name": "Chicken Nuggets",
            "ingredients": "chicken nuggets",
            "why": "A 6-piece of nuggets, without fries.",
            "tip": "",
            "tip_ingredients": "",
        },
    ],
    "Subway": [
        {
            "name": "Turkey Breast",
            "ingredients": "turkey breast",
            "why": "Turkey on a 6-inch, the lighter of the sandwiches in the local table.",
            "tip": "",
            "tip_ingredients": "",
        },
        {
            "name": "Veggie Delite",
            "ingredients": "veggie delite",
            "why": "Vegetables on a 6-inch. Add turkey if you want more protein.",
            "tip": "Add turkey breast.",
            "tip_ingredients": "turkey breast",
        },
        {
            "name": "Rotisserie-Style Chicken",
            "ingredients": "rotisserie-style chicken",
            "why": "Chicken on a 6-inch instead of a richer salad sandwich.",
            "tip": "",
            "tip_ingredients": "",
        },
    ],
}


def chain_name(text: str) -> str | None:
    folded = re.sub(r"[^a-z0-9]+", "", (text or "").lower())
    if not folded:
        return None
    if folded == "cfa":
        return "Chick-fil-A"
    if folded == "bk":
        return "Burger King"
    for key, display in _ALIASES:
        if key in folded:
            return display
    return None


def no_key_message() -> str:
    names = ", ".join(FALLBACK_CHAINS[:-1]) + f", and {FALLBACK_CHAINS[-1]}"
    return (
        f"I can show {names} without a key. "
        "Connect a Grok key for a restaurant that isn't on that list."
    )


def local_fast_food(query: str) -> FastFoodResult | None:
    """Three realistic orders for a chain we already know, or None."""
    display = chain_name(query)
    if display is None:
        return None
    chain_data = find_chain(display)
    rows = _DB_ORDERS.get(display)
    if chain_data and rows:
        orders = [_db_card(display, chain_data, row) for row in rows]
        note = "Built from the local fast-food ingredient database."
    elif display in _ESTIMATES:
        orders = [_estimate_card(display, row) for row in _ESTIMATES[display]]
        note = "Typical orders. Calories are an estimate, not a cited menu page."
    else:
        return None
    orders = [order for order in orders if order is not None]
    if not orders:
        return None
    orders.sort(key=lambda card: (-card.score, card.name))
    return FastFoodResult(restaurant=display, note=note, orders=orders[:5])


def _published(chain_data: dict, text: str):
    matched = match_ingredients(text, chain_data)
    label = chain_data.get("display_name") or "chain"
    facts = sum_macros(
        matched,
        source_url=str(chain_data.get("source_url") or ""),
        source_label=f"Published by {label} (ingredient sum)",
    )
    if facts is None:
        return None
    return view_from_facts(facts)


def _db_card(display: str, chain_data: dict, row: dict):
    macros = _published(chain_data, row["ingredients"])
    if macros is None:
        return None
    tip_ingredients = row.get("tip_ingredients") or ""
    tip_macros = _published(chain_data, tip_ingredients) if tip_ingredients else None
    return card_from_estimate(
        name=row["name"],
        brand=display,
        ingredients=row["ingredients"],
        why=row["why"],
        item_type="meal",
        macros=macros,
        rubric="fast_food",
        tip=row.get("tip", ""),
        tip_ingredients=tip_ingredients,
        tip_macros=tip_macros,
    )


def _estimate_card(brand: str, row: dict):
    serving = row.get("serving", "")
    macros = clean_macros(row, serving)
    tip_macros = clean_macros(
        {
            "calories": row.get("tip_calories"),
            "protein_g": row.get("tip_protein_g"),
            "carbs_g": row.get("tip_carbs_g"),
            "fat_g": row.get("tip_fat_g"),
            "fiber_g": row.get("tip_fiber_g"),
            "sugar_g": row.get("tip_sugar_g"),
            "sodium_mg": row.get("tip_sodium_mg"),
            "serving": serving,
        },
        serving,
    )
    card = card_from_estimate(
        name=row["name"],
        brand=brand,
        ingredients=row["ingredients"],
        why=row["why"],
        item_type="meal",
        macros=macros,
        rubric="fast_food",
        tip=row.get("tip", ""),
        tip_ingredients=row.get("tip_ingredients", ""),
        tip_macros=tip_macros if row.get("tip_ingredients") else None,
    )
    if card.macro_line == "Grok estimate.":
        card.macro_line = "Estimate."
    return card


def _item(**fields) -> dict:
    return fields


# calories / protein / carbs / fat are per item. These chains are not in
# data/fast_food.json, so the numbers stay labeled Estimate.
_ESTIMATES = {
    "Burger King": [
        _item(
            name="Hamburger",
            ingredients="beef, bun, ketchup, pickle, onion",
            why="The basic hamburger, without cheese or mayonnaise.",
            serving="1 sandwich",
            calories=250, protein_g=13, carbs_g=28, fat_g=10, fiber_g=1, sugar_g=6, sodium_mg=560,
            tip="Skip the ketchup.",
            tip_ingredients="beef, bun, pickle, onion",
            tip_calories=230, tip_protein_g=13, tip_carbs_g=25, tip_fat_g=9, tip_sugar_g=4, tip_sodium_mg=500,
        ),
        _item(
            name="Whopper Jr.",
            ingredients="beef, bun, lettuce, tomato, pickle, onion, ketchup, mayonnaise",
            why="The smaller Whopper. Mayonnaise is the extra fat versus the plain hamburger.",
            serving="1 sandwich",
            calories=370, protein_g=15, carbs_g=32, fat_g=20, fiber_g=2, sugar_g=7, sodium_mg=520,
            tip="Ask for no mayonnaise.",
            tip_ingredients="beef, bun, lettuce, tomato, pickle, onion, ketchup",
            tip_calories=280, tip_protein_g=15, tip_carbs_g=31, tip_fat_g=11, tip_sugar_g=7, tip_sodium_mg=480,
        ),
        _item(
            name="Egg and Cheese Croissan'wich",
            ingredients="croissant, egg, american cheese",
            why="A breakfast sandwich without the sausage. The croissant is the rich part.",
            serving="1 sandwich",
            calories=340, protein_g=12, carbs_g=26, fat_g=20, fiber_g=1, sugar_g=4, sodium_mg=680,
            tip="",
            tip_ingredients="",
        ),
    ],
    "Taco Bell": [
        _item(
            name="Soft Chicken Taco",
            ingredients="flour tortilla, grilled chicken, lettuce, cheese",
            why="Chicken in a soft tortilla. Fresco style, with salsa instead of cheese, is the lighter version.",
            serving="1 taco",
            calories=180, protein_g=11, carbs_g=18, fat_g=7, fiber_g=2, sugar_g=1, sodium_mg=480,
            tip="Order it fresco style, with tomatoes instead of cheese.",
            tip_ingredients="flour tortilla, grilled chicken, lettuce, tomato",
            tip_calories=150, tip_protein_g=10, tip_carbs_g=17, tip_fat_g=4, tip_sugar_g=1, tip_sodium_mg=420,
        ),
        _item(
            name="Chicken Power Menu Bowl",
            ingredients="grilled chicken, rice, black beans, lettuce, tomato, guacamole",
            why="Chicken, rice, and beans in a bowl, without the fried shell.",
            serving="1 bowl",
            calories=480, protein_g=26, carbs_g=52, fat_g=18, fiber_g=8, sugar_g=3, sodium_mg=1180,
            tip="Ask for no rice.",
            tip_ingredients="grilled chicken, black beans, lettuce, tomato, guacamole",
            tip_calories=360, tip_protein_g=24, tip_carbs_g=24, tip_fat_g=16, tip_sugar_g=2, tip_sodium_mg=900,
        ),
        _item(
            name="Black Beans and Rice",
            ingredients="black beans, rice",
            why="A side, not a combo. Useful when the rest of the order is already a taco.",
            serving="1 side",
            calories=190, protein_g=6, carbs_g=36, fat_g=3, fiber_g=6, sugar_g=1, sodium_mg=500,
            tip="",
            tip_ingredients="",
        ),
    ],
    "Starbucks": [
        _item(
            name="Classic Oatmeal",
            ingredients="rolled oats, water",
            why="Plain oatmeal before the brown sugar and the dried fruit go on.",
            serving="1 bowl",
            calories=160, protein_g=5, carbs_g=28, fat_g=3, fiber_g=4, sugar_g=0, sodium_mg=125,
            tip="Leave the brown sugar packet out.",
            tip_ingredients="rolled oats, water",
            tip_calories=160, tip_protein_g=5, tip_carbs_g=28, tip_fat_g=3, tip_sugar_g=0, tip_sodium_mg=125,
        ),
        _item(
            name="Egg White Bites",
            ingredients="egg white, cheese, red pepper",
            why="Two egg white bites. A small breakfast that is not a pastry.",
            serving="2 bites",
            calories=170, protein_g=12, carbs_g=11, fat_g=8, fiber_g=0, sugar_g=2, sodium_mg=500,
            tip="",
            tip_ingredients="",
        ),
        _item(
            name="Spinach, Feta and Egg White Wrap",
            ingredients="whole wheat wrap, egg white, spinach, feta",
            why="Egg white and spinach in a wrap. The wrap is most of the carbohydrates.",
            serving="1 wrap",
            calories=290, protein_g=20, carbs_g=33, fat_g=8, fiber_g=3, sugar_g=4, sodium_mg=840,
            tip="",
            tip_ingredients="",
        ),
    ],
    "Panera": [
        _item(
            name="Turkey Sandwich on Whole Grain",
            ingredients="turkey, whole grain bread, lettuce, tomato, onion, mustard",
            why="Turkey on the whole grain loaf with mustard instead of mayonnaise.",
            serving="1 half sandwich",
            calories=280, protein_g=18, carbs_g=32, fat_g=8, fiber_g=4, sugar_g=4, sodium_mg=720,
            tip="",
            tip_ingredients="",
        ),
        _item(
            name="Greek Salad with Chicken",
            ingredients="grilled chicken, romaine, tomato, cucumber, olive, feta",
            why="Chicken on the greek salad. Ask for the dressing on the side.",
            serving="1 salad",
            calories=380, protein_g=32, carbs_g=12, fat_g=22, fiber_g=3, sugar_g=4, sodium_mg=900,
            tip="Keep half the dressing on the side.",
            tip_ingredients="grilled chicken, romaine, tomato, cucumber, olive, feta",
            tip_calories=330, tip_protein_g=31, tip_carbs_g=12, tip_fat_g=16, tip_sugar_g=4, tip_sodium_mg=820,
        ),
        _item(
            name="Steel Cut Oatmeal",
            ingredients="steel cut oats, water, almonds",
            why="Oatmeal with almonds. Leave the honey off if you want less sugar.",
            serving="1 bowl",
            calories=340, protein_g=10, carbs_g=52, fat_g=10, fiber_g=8, sugar_g=8, sodium_mg=180,
            tip="Skip the honey.",
            tip_ingredients="steel cut oats, water, almonds",
            tip_calories=300, tip_protein_g=10, tip_carbs_g=42, tip_fat_g=10, tip_sugar_g=2, tip_sodium_mg=170,
        ),
    ],
    "Dunkin'": [
        _item(
            name="Egg White and Veggie Omelet",
            ingredients="egg white, spinach, pepper, onion, cheese",
            why="The egg white omelet, without a croissant or a donut next to it.",
            serving="1 omelet",
            calories=290, protein_g=21, carbs_g=6, fat_g=20, fiber_g=1, sugar_g=2, sodium_mg=680,
            tip="Skip the cheese if they will make it that way.",
            tip_ingredients="egg white, spinach, pepper, onion",
            tip_calories=180, tip_protein_g=16, tip_carbs_g=5, tip_fat_g=10, tip_sugar_g=2, tip_sodium_mg=480,
        ),
        _item(
            name="Turkey Sausage Sandwich",
            ingredients="english muffin, egg, turkey sausage, cheese",
            why="Turkey sausage on an english muffin rather than the croissant sandwich.",
            serving="1 sandwich",
            calories=410, protein_g=22, carbs_g=36, fat_g=18, fiber_g=2, sugar_g=4, sodium_mg=980,
            tip="Ask for no cheese.",
            tip_ingredients="english muffin, egg, turkey sausage",
            tip_calories=360, tip_protein_g=20, tip_carbs_g=35, tip_fat_g=14, tip_sugar_g=4, tip_sodium_mg=860,
        ),
        _item(
            name="Avocado Toast",
            ingredients="sourdough, avocado",
            why="Toast and avocado. A smaller breakfast than the sausage sandwich.",
            serving="1 toast",
            calories=240, protein_g=6, carbs_g=26, fat_g=13, fiber_g=5, sugar_g=2, sodium_mg=320,
            tip="",
            tip_ingredients="",
        ),
    ],
}
