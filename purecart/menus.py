"""Orders we can show without calling Grok.

Chipotle is added up from the published ingredient sheet. The other chains are
typical orders with estimated calories, so the page still has something to
show when a live menu search does not come back.
"""

import re

from purecart.cart import card_from_estimate, clean_macros, view_from_facts
from purecart.chipotle import facts_for_order, sample_orders
from purecart.nutrition import chain_match
from purecart.schemas import FastFoodResult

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
    matched = chain_match(text)
    return matched[0] if matched else None


def local_fast_food(query: str) -> FastFoodResult | None:
    """Three realistic orders for a chain we already know, or None."""
    display = chain_name(query)
    if display is None:
        return None
    if display == "Chipotle":
        orders = [_chipotle_card(row) for row in sample_orders()]
        note = "Built from Chipotle's published ingredient sheet."
    else:
        orders = [_estimate_card(display, row) for row in _MENUS[display]]
        note = "Typical orders. Calories are an estimate, not a cited menu page."
    orders.sort(key=lambda card: (-card.score, card.name))
    return FastFoodResult(restaurant=display, note=note, orders=orders[:5])


def _chipotle_card(row: dict):
    text = f"{row['name']} {row['ingredients']}"
    tip_text = f"{row.get('tip', '')} {row.get('tip_ingredients', '')}"
    return card_from_estimate(
        name=row["name"],
        brand="Chipotle",
        ingredients=row["ingredients"],
        why=row["why"],
        item_type="meal",
        macros=view_from_facts(facts_for_order(text)),
        rubric="fast_food",
        tip=row.get("tip", ""),
        tip_ingredients=row.get("tip_ingredients", ""),
        tip_macros=view_from_facts(facts_for_order(tip_text)) if row.get("tip_ingredients") else None,
    )


def _estimate_card(brand: str, row: dict):
    macros = clean_macros(row, row.get("serving", ""))
    tip_macros = clean_macros(
        {
            "calories": row.get("tip_calories"),
            "protein_g": row.get("tip_protein_g"),
            "carbs_g": row.get("tip_carbs_g"),
            "fat_g": row.get("tip_fat_g"),
            "fiber_g": row.get("tip_fiber_g"),
            "sugar_g": row.get("tip_sugar_g"),
            "sodium_mg": row.get("tip_sodium_mg"),
            "serving": row.get("serving", ""),
        },
        row.get("serving", ""),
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


# calories / protein / carbs / fat are per item. Sugar stays within the carbs.
_MENUS = {
    "McDonald's": [
        _item(
            name="Hamburger",
            ingredients="beef, bun, ketchup, pickle, onion, mustard",
            why="The small hamburger is the plain version of the menu. No cheese and no special sauce.",
            serving="1 sandwich",
            calories=250, protein_g=12, carbs_g=31, fat_g=9, fiber_g=1, sugar_g=6, sodium_mg=510,
            tip="Skip the ketchup.",
            tip_ingredients="beef, bun, pickle, onion, mustard",
            tip_calories=230, tip_protein_g=12, tip_carbs_g=28, tip_fat_g=8, tip_sugar_g=4, tip_sodium_mg=480,
        ),
        _item(
            name="Egg McMuffin",
            ingredients="english muffin, egg, canadian bacon, american cheese",
            why="Egg and the muffin make a normal breakfast. It is smaller than the biscuit sandwiches.",
            serving="1 sandwich",
            calories=310, protein_g=17, carbs_g=30, fat_g=13, fiber_g=2, sugar_g=3, sodium_mg=770,
            tip="Ask for it without cheese.",
            tip_ingredients="english muffin, egg, canadian bacon",
            tip_calories=260, tip_protein_g=15, tip_carbs_g=29, tip_fat_g=9, tip_sugar_g=3, tip_sodium_mg=680,
        ),
        _item(
            name="Big Mac",
            ingredients="beef, bun, american cheese, lettuce, pickle, onion, special sauce",
            why="Two patties and the sauce make this the heavier burger. The hamburger is the lighter swap.",
            serving="1 sandwich",
            calories=590, protein_g=25, carbs_g=46, fat_g=34, fiber_g=3, sugar_g=9, sodium_mg=1050,
            tip="Order a hamburger instead of the Big Mac.",
            tip_ingredients="beef, bun, ketchup, pickle, onion, mustard",
            tip_calories=250, tip_protein_g=12, tip_carbs_g=31, tip_fat_g=9, tip_sugar_g=6, tip_sodium_mg=510,
        ),
    ],
    "Chick-fil-A": [
        _item(
            name="Grilled Nuggets",
            ingredients="grilled chicken breast",
            why="Eight grilled nuggets are just chicken. No breading.",
            serving="8 count",
            calories=130, protein_g=25, carbs_g=1, fat_g=3, fiber_g=0, sugar_g=0, sodium_mg=440,
            tip="Skip the sauce, or use a few packets of the buffalo.",
            tip_ingredients="grilled chicken breast",
            tip_calories=130, tip_protein_g=25, tip_carbs_g=1, tip_fat_g=3, tip_sugar_g=0, tip_sodium_mg=440,
        ),
        _item(
            name="Grilled Chicken Sandwich",
            ingredients="grilled chicken, bun, lettuce, tomato",
            why="Grilled chicken on a bun, with lettuce and tomato. No pickles in a sauce.",
            serving="1 sandwich",
            calories=390, protein_g=28, carbs_g=44, fat_g=12, fiber_g=3, sugar_g=6, sodium_mg=770,
            tip="Skip the bun and eat the chicken with the lettuce.",
            tip_ingredients="grilled chicken, lettuce, tomato",
            tip_calories=200, tip_protein_g=25, tip_carbs_g=4, tip_fat_g=8, tip_sugar_g=2, tip_sodium_mg=600,
        ),
        _item(
            name="Egg White Grill",
            ingredients="grilled chicken, egg white, english muffin, american cheese",
            why="A breakfast sandwich built on grilled chicken instead of a fried biscuit.",
            serving="1 sandwich",
            calories=290, protein_g=26, carbs_g=29, fat_g=8, fiber_g=1, sugar_g=2, sodium_mg=780,
            tip="Ask for no cheese.",
            tip_ingredients="grilled chicken, egg white, english muffin",
            tip_calories=240, tip_protein_g=23, tip_carbs_g=28, tip_fat_g=4, tip_sugar_g=2, tip_sodium_mg=650,
        ),
    ],
    "Wendy's": [
        _item(
            name="Jr. Hamburger",
            ingredients="beef, bun, ketchup, pickle, onion, mustard",
            why="The junior hamburger is the small plain burger. It is the realistic lighter order.",
            serving="1 sandwich",
            calories=250, protein_g=13, carbs_g=25, fat_g=11, fiber_g=1, sugar_g=5, sodium_mg=460,
            tip="Skip the ketchup.",
            tip_ingredients="beef, bun, pickle, onion, mustard",
            tip_calories=230, tip_protein_g=13, tip_carbs_g=22, tip_fat_g=10, tip_sugar_g=3, tip_sodium_mg=420,
        ),
        _item(
            name="Grilled Chicken Sandwich",
            ingredients="grilled chicken, bun, lettuce, tomato",
            why="Grilled chicken instead of the breaded sandwich. Lettuce and tomato come on it.",
            serving="1 sandwich",
            calories=370, protein_g=34, carbs_g=40, fat_g=8, fiber_g=2, sugar_g=7, sodium_mg=780,
            tip="Skip the bun.",
            tip_ingredients="grilled chicken, lettuce, tomato",
            tip_calories=180, tip_protein_g=30, tip_carbs_g=4, tip_fat_g=4, tip_sugar_g=2, tip_sodium_mg=600,
        ),
        _item(
            name="Dave's Single",
            ingredients="beef, bun, american cheese, lettuce, tomato, onion, pickle, mayonnaise",
            why="The quarter-pound burger with cheese and mayonnaise. The junior hamburger is the smaller order.",
            serving="1 sandwich",
            calories=590, protein_g=29, carbs_g=39, fat_g=35, fiber_g=2, sugar_g=8, sodium_mg=1080,
            tip="Skip the mayonnaise and the cheese.",
            tip_ingredients="beef, bun, lettuce, tomato, onion, pickle",
            tip_calories=430, tip_protein_g=25, tip_carbs_g=37, tip_fat_g=18, tip_sugar_g=7, tip_sodium_mg=800,
        ),
    ],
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
            tip="Ask for the egg and cheese on a bagel instead of the croissant if they offer it.",
            tip_ingredients="egg, american cheese, english muffin",
            tip_calories=290, tip_protein_g=14, tip_carbs_g=26, tip_fat_g=14, tip_sugar_g=3, tip_sodium_mg=640,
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
    "Subway": [
        _item(
            name="6-inch Turkey",
            ingredients="turkey, 9-grain wheat bread, lettuce, tomato, cucumber, onion",
            why="Turkey on the wheat bread with vegetables, and no mayonnaise or cheese.",
            serving="6 inch",
            calories=280, protein_g=18, carbs_g=40, fat_g=4, fiber_g=5, sugar_g=6, sodium_mg=760,
            tip="Ask for extra vegetables and no cheese.",
            tip_ingredients="turkey, 9-grain wheat bread, lettuce, tomato, cucumber, onion",
            tip_calories=280, tip_protein_g=18, tip_carbs_g=40, tip_fat_g=4, tip_sugar_g=6, tip_sodium_mg=760,
        ),
        _item(
            name="6-inch Veggie Delite",
            ingredients="9-grain wheat bread, lettuce, tomato, cucumber, onion, green pepper",
            why="Vegetables on wheat bread. Add turkey if you want more protein.",
            serving="6 inch",
            calories=200, protein_g=8, carbs_g=38, fat_g=2, fiber_g=5, sugar_g=5, sodium_mg=280,
            tip="Add a portion of turkey.",
            tip_ingredients="turkey, 9-grain wheat bread, lettuce, tomato, cucumber, onion, green pepper",
            tip_calories=280, tip_protein_g=18, tip_carbs_g=40, tip_fat_g=3, tip_sugar_g=5, tip_sodium_mg=640,
        ),
        _item(
            name="6-inch Roast Beef",
            ingredients="roast beef, 9-grain wheat bread, lettuce, tomato, onion",
            why="Roast beef instead of a meatball or a tuna salad, which carry more sauce.",
            serving="6 inch",
            calories=320, protein_g=24, carbs_g=40, fat_g=5, fiber_g=5, sugar_g=6, sodium_mg=700,
            tip="Skip the cheese and the oil.",
            tip_ingredients="roast beef, 9-grain wheat bread, lettuce, tomato, onion",
            tip_calories=320, tip_protein_g=24, tip_carbs_g=40, tip_fat_g=5, tip_sugar_g=6, tip_sodium_mg=700,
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
            tip="Eat it with the oatmeal if you want more food, not a croissant.",
            tip_ingredients="whole wheat wrap, egg white, spinach, feta",
            tip_calories=290, tip_protein_g=20, tip_carbs_g=33, tip_fat_g=8, tip_sugar_g=4, tip_sodium_mg=840,
        ),
    ],
    "Panera": [
        _item(
            name="Turkey Sandwich on Whole Grain",
            ingredients="turkey, whole grain bread, lettuce, tomato, onion, mustard",
            why="Turkey on the whole grain loaf with mustard instead of mayonnaise.",
            serving="1 half sandwich",
            calories=280, protein_g=18, carbs_g=32, fat_g=8, fiber_g=4, sugar_g=4, sodium_mg=720,
            tip="Skip the mayonnaise and use mustard.",
            tip_ingredients="turkey, whole grain bread, lettuce, tomato, onion, mustard",
            tip_calories=280, tip_protein_g=18, tip_carbs_g=32, tip_fat_g=8, tip_sugar_g=4, tip_sodium_mg=720,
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
