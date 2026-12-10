"""Load the Open Food Facts extract and score every row up front."""

import csv
import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache

from purecart.config import CATEGORY_META
from purecart.ingredients import IngredientReport, looks_like_meat, split_ingredients
from purecart.nutrition import NutritionFacts, load_nutrition_table
from purecart.paths import PRODUCTS_CSV
from purecart.scoring import Nutrition, ScoreBreakdown, score_product

_NUTRITION_NOISE = re.compile(
    r"calories|daily (?:diet|value)|serving|contributes|nutrition",
    re.IGNORECASE,
)


@dataclass
class Product:
    code: str
    name: str
    brand: str
    category: str
    item_type: str
    group: str
    ingredients: str
    nova: int | None
    sugars_100g: float | None
    added_sugars_100g: float | None
    quantity: str
    scans: float
    stores: str
    reliable: bool
    is_meat: bool
    score: ScoreBreakdown
    facts: NutritionFacts | None = None

    @property
    def report(self) -> IngredientReport:
        return self.score.report


@dataclass
class Catalog:
    products: list[Product]

    def __post_init__(self):
        self.by_code = {product.code: product for product in self.products}

    def __len__(self):
        return len(self.products)

    def get(self, code: str) -> Product | None:
        return self.by_code.get(str(code).strip())


def _clean(value: str | None) -> str:
    return re.sub(r"\s+", " ", (value or "")).strip()


def _number(value: str | None) -> float | None:
    text = _clean(value)
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _nova(value: str | None) -> int | None:
    number = _number(value)
    if number is None:
        return None
    nova = int(number)
    return nova if nova in {1, 2, 3, 4} else None


def _brand(value: str) -> str:
    text = _clean(value)
    if not text:
        return "Unknown brand"
    return text.split(",")[0].strip() or "Unknown brand"


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z]{3,}", text.lower())


def list_is_reliable(
    words: list[str],
    text: str,
    n_ingredients: int,
    word_counts: Counter,
    catalog_size: int,
) -> bool:
    """Drop garbled photo-scan lists so they are not offered as swaps.

    The rare-word check needs a real catalog behind it. A handful of rows
    would mark every word rare.
    """
    if not words:
        return False
    if len(text) > 60 and n_ingredients <= 1:
        return False
    if _NUTRITION_NOISE.search(text):
        return False
    if catalog_size < 80:
        return True
    rare = sum(1 for word in words if word_counts[word] < 3)
    return rare / len(words) <= 0.12


def meta_for(category: str, name: str = "") -> tuple[str, str]:
    if category in CATEGORY_META:
        return CATEGORY_META[category]
    low = f"{category} {name}".lower()
    if any(word in low for word in ("soda", "juice", "water", "tea", "drink")):
        return "drink", "drinks"
    if any(word in low for word in ("yogurt", "milk", "cheese")):
        return "dairy", "dairy or alternatives"
    if any(word in low for word in ("bread", "pasta", "rice", "oat", "cereal")):
        return "grain", "grains and carbs"
    return "packaged", "pantry or seasonings"


def product_from_fields(
    *,
    code: str,
    name: str,
    brand: str,
    category: str,
    ingredients: str,
    nova: int | None = None,
    sugars_100g: float | None = None,
    added_sugars_100g: float | None = None,
    quantity: str = "",
    scans: float = 0,
    stores: str = "",
    reliable: bool = True,
    rubric: str = "grocery",
    facts: NutritionFacts | None = None,
) -> Product:
    item_type, group = meta_for(category, name)
    meat = looks_like_meat(name, category, ingredients)
    nutrition = None
    if facts is not None and facts.calories is not None:
        nutrition = Nutrition(
            serving=facts.serving,
            calories=facts.calories,
            protein_g=facts.protein_g,
            carbs_g=facts.carbs_g,
            fat_g=facts.fat_g,
            fiber_g=facts.fiber_g,
            sugar_g=facts.sugar_g,
            sodium_mg=facts.sodium_mg,
            source="open_food_facts",
        )
    scored = score_product(
        ingredients,
        nova_group=nova,
        sugars_100g=sugars_100g,
        added_sugars_100g=added_sugars_100g,
        nutrition=nutrition,
        item_type=item_type,
        category=category,
        name=name,
        rubric=rubric,
        reliable=reliable,
        is_meat=meat,
    )
    return Product(
        code=str(code),
        name=name or "Unnamed product",
        brand=brand or "Unknown brand",
        category=category,
        item_type=item_type,
        group=group,
        ingredients=ingredients,
        nova=nova,
        sugars_100g=sugars_100g,
        added_sugars_100g=added_sugars_100g,
        quantity=quantity,
        scans=scans,
        stores=stores,
        reliable=reliable,
        is_meat=meat,
        score=scored,
        facts=facts,
    )


def load_catalog(path=None) -> Catalog:
    """Read the CSV, drop empty ingredient lists, and score each product."""
    csv_path = str(path or PRODUCTS_CSV)
    with open(csv_path, newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))

    prepared = []
    seen = set()
    for row in rows:
        code = _clean(row.get("code"))
        ingredients = _clean(row.get("ingredients_text"))
        if not code or code in seen or len(ingredients) <= 3:
            continue
        seen.add(code)
        prepared.append(
            {
                "code": code,
                "name": _clean(row.get("product_name")) or "Unnamed product",
                "brand": _brand(row.get("brands", "")),
                "category": _clean(row.get("category")),
                "ingredients": ingredients,
                "nova": _nova(row.get("nova_group")),
                "sugars_100g": _number(row.get("sugars_100g")),
                "added_sugars_100g": _number(row.get("added-sugars_100g")),
                "quantity": _clean(row.get("quantity")),
                "scans": _number(row.get("unique_scans_n")) or 0,
                "stores": _clean(row.get("stores")),
            }
        )

    word_counts = Counter()
    word_rows = []
    for item in prepared:
        words = _words(item["ingredients"])
        word_rows.append(words)
        word_counts.update(words)

    table = load_nutrition_table() if path is None else {}
    products = []
    for item, words in zip(prepared, word_rows):
        reliable = list_is_reliable(
            words,
            item["ingredients"],
            len(split_ingredients(item["ingredients"])),
            word_counts,
            len(prepared),
        )
        products.append(
            product_from_fields(reliable=reliable, facts=table.get(item["code"]), **item)
        )
    return Catalog(products)


@lru_cache(maxsize=1)
def get_catalog() -> Catalog:
    return load_catalog()
