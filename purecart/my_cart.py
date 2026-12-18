"""The shopper's saved My Cart. Separate from a generated Smart Cart list.

Items dedupe by barcode or by normalized name. Quantity goes up when the
same product or ingredient is added again. Export groups rows by grocery aisle.
Macro totals for recipes are added here, in Python, from the numbers we have.
"""

import csv
import io
import re
from dataclasses import dataclass, field

from purecart.catalog import meta_for
from purecart.config import GROUP_ORDER
from purecart.ingredients import split_ingredients
from purecart.schemas import Card, MacroView
from purecart.scoring import score_product

_NON_ALNUM = re.compile(r"[^a-z0-9]+")


def normalize_name(name: str) -> str:
    return _NON_ALNUM.sub(" ", (name or "").lower()).strip()


def line_key(barcode: str, name: str) -> str:
    code = (barcode or "").strip()
    if code:
        return f"code:{code}"
    return f"name:{normalize_name(name)}"


def barcode_from_card(card) -> str:
    code = str(getattr(card, "id", "") or "").strip()
    if code.isdigit():
        return code
    return ""


def clean_ingredient_name(text: str) -> str:
    cleaned = re.sub(r"\s+", " ", text or "").strip(" .;*")
    if len(cleaned) > 80:
        return cleaned[:79].rstrip() + "…"
    return cleaned


def ingredient_parts(text: str) -> list[str]:
    parts = []
    seen = set()
    for part in split_ingredients(text):
        name = clean_ingredient_name(part)
        key = normalize_name(name)
        if not key or key in seen:
            continue
        seen.add(key)
        parts.append(name)
    return parts


@dataclass
class LineMacros:
    serving: str = ""
    calories: float | None = None
    protein_g: float | None = None
    carbs_g: float | None = None
    fat_g: float | None = None
    fiber_g: float | None = None
    sugar_g: float | None = None
    sodium_mg: float | None = None
    source: str = ""


@dataclass
class CartLine:
    key: str
    name: str
    brand: str = ""
    barcode: str = ""
    quantity: int = 1
    score: int | None = None
    color: str = "yellow"
    certified: bool = False
    aisle: str = "pantry or seasonings"
    category: str = ""
    ingredients: str = ""
    kind: str = "product"  # product or ingredient
    parent: str = ""
    macros: LineMacros = field(default_factory=LineMacros)


@dataclass
class ShoppingCart:
    lines: list[CartLine] = field(default_factory=list)


@dataclass
class MacroTotals:
    calories: float = 0
    protein_g: float = 0
    carbs_g: float = 0
    fat_g: float = 0
    counted: int = 0
    skipped: list[str] = field(default_factory=list)

    @property
    def caption(self) -> str:
        if self.counted == 0:
            return "No per-serving numbers to add up."
        text = (
            f"{self.calories:.0f} kcal · {self.protein_g:.0f} g protein · "
            f"{self.carbs_g:.0f} g carbs · {self.fat_g:.0f} g fat. Added up in the app."
        )
        if self.skipped:
            text += " Skipped " + ", ".join(self.skipped) + " (no calorie number)."
        return text


@dataclass
class RecipeUse:
    id: str
    name: str
    servings: float


@dataclass
class RecipeView:
    title: str
    servings: int
    note: str
    steps: list[str]
    uses: list[RecipeUse]
    totals: MacroTotals


def _aisle_for(category: str, name: str, group: str = "") -> str:
    if group:
        return group
    _item_type, aisle = meta_for(category or "", name or "")
    return aisle or "pantry or seasonings"


def _macros_from_obj(source) -> LineMacros:
    if source is None or getattr(source, "calories", None) is None:
        return LineMacros()
    return LineMacros(
        serving=getattr(source, "serving", "") or "",
        calories=source.calories,
        protein_g=getattr(source, "protein_g", None),
        carbs_g=getattr(source, "carbs_g", None),
        fat_g=getattr(source, "fat_g", None),
        fiber_g=getattr(source, "fiber_g", None),
        sugar_g=getattr(source, "sugar_g", None),
        sodium_mg=getattr(source, "sodium_mg", None),
        source=getattr(source, "source", "") or "",
    )


def find_line(cart: ShoppingCart, *, barcode: str = "", name: str = "") -> CartLine | None:
    code = (barcode or "").strip()
    norm = normalize_name(name)
    if code:
        for line in cart.lines:
            if line.barcode and line.barcode == code:
                return line
    if norm:
        for line in cart.lines:
            if normalize_name(line.name) == norm:
                return line
    return None


def find_by_key(cart: ShoppingCart, key: str) -> CartLine | None:
    for line in cart.lines:
        if line.key == key:
            return line
    return None


def quantity_of(cart: ShoppingCart, *, barcode: str = "", name: str = "") -> int:
    line = find_line(cart, barcode=barcode, name=name)
    if line is None:
        return 0
    return int(line.quantity)


def _clamp_qty(quantity: int) -> int:
    try:
        quantity = int(quantity)
    except (TypeError, ValueError):
        quantity = 1
    return max(1, min(quantity, 99))


def _insert(cart: ShoppingCart, line: CartLine, quantity: int) -> CartLine:
    existing = find_line(cart, barcode=line.barcode, name=line.name)
    amount = _clamp_qty(quantity)
    if existing is None:
        line.quantity = amount
        if not line.key:
            line.key = line_key(line.barcode, line.name)
        cart.lines.append(line)
        return line
    existing.quantity += amount
    if line.barcode and not existing.barcode:
        existing.barcode = line.barcode
    if line.macros.calories is not None and existing.macros.calories is None:
        existing.macros = line.macros
    return existing


def add_product(cart: ShoppingCart, product, quantity: int = 1) -> CartLine:
    barcode = str(getattr(product, "code", "") or "").strip()
    name = getattr(product, "name", "") or "Unnamed product"
    score = getattr(product, "score", None)
    line = CartLine(
        key=line_key(barcode, name),
        name=name,
        brand=getattr(product, "brand", "") or "",
        barcode=barcode,
        score=None if score is None else int(score.total),
        color="yellow" if score is None else score.color,
        certified=bool(score and score.certified),
        aisle=_aisle_for(getattr(product, "category", ""), name, getattr(product, "group", "")),
        category=getattr(product, "category", "") or "",
        ingredients=getattr(product, "ingredients", "") or "",
        kind="product",
        macros=_macros_from_obj(getattr(product, "facts", None)),
    )
    return _insert(cart, line, quantity)


def add_card(cart: ShoppingCart, card, quantity: int = 1) -> CartLine:
    barcode = barcode_from_card(card)
    name = getattr(card, "name", "") or "Unnamed product"
    macros = getattr(card, "macros", None)
    line = CartLine(
        key=line_key(barcode, name),
        name=name,
        brand=getattr(card, "brand", "") or "",
        barcode=barcode,
        score=getattr(card, "score", None),
        color=getattr(card, "color", "") or "yellow",
        certified=bool(getattr(card, "certified", False)),
        aisle=_aisle_for(getattr(card, "category", ""), name, getattr(card, "group", "")),
        category=getattr(card, "category", "") or "",
        ingredients=getattr(card, "ingredients", "") or "",
        kind="product",
        macros=_macros_from_obj(macros),
    )
    return _insert(cart, line, quantity)


def add_cards(cart: ShoppingCart, cards) -> int:
    count = 0
    for card in cards:
        add_card(cart, card, quantity=1)
        count += 1
    return count


def add_ingredient(
    cart: ShoppingCart,
    name: str,
    *,
    parent: str = "",
    quantity: int = 1,
) -> CartLine | None:
    cleaned = clean_ingredient_name(name)
    if not normalize_name(cleaned):
        return None
    item_type, aisle = meta_for("", cleaned)
    scored = score_product(cleaned, item_type=item_type or "packaged", name=cleaned)
    line = CartLine(
        key=line_key("", cleaned),
        name=cleaned,
        barcode="",
        score=int(scored.total),
        color=scored.color,
        certified=bool(scored.certified),
        aisle=aisle,
        ingredients=cleaned,
        kind="ingredient",
        parent=(parent or "").strip(),
    )
    return _insert(cart, line, quantity)


def change_quantity(cart: ShoppingCart, key: str, delta: int) -> CartLine | None:
    line = find_by_key(cart, key)
    if line is None:
        return None
    try:
        step = int(delta)
    except (TypeError, ValueError):
        step = 0
    line.quantity = int(line.quantity) + step
    if line.quantity < 1:
        cart.lines.remove(line)
        return None
    line.quantity = min(line.quantity, 99)
    return line


def remove_line(cart: ShoppingCart, key: str) -> CartLine | None:
    line = find_by_key(cart, key)
    if line is None:
        return None
    cart.lines.remove(line)
    return line


def remove_match(cart: ShoppingCart, query: str) -> CartLine | None:
    """Remove one line by barcode, exact name, or a name/brand fragment."""
    raw = (query or "").strip()
    if not raw:
        return None
    for line in cart.lines:
        if line.barcode and line.barcode == raw:
            cart.lines.remove(line)
            return line
    norm = normalize_name(raw)
    if not norm:
        return None
    for line in cart.lines:
        blob = normalize_name(f"{line.brand} {line.name}")
        if blob == norm or normalize_name(line.name) == norm:
            cart.lines.remove(line)
            return line
    matches = []
    for line in cart.lines:
        blob = normalize_name(f"{line.brand} {line.name}")
        if norm in blob:
            matches.append(line)
    if not matches:
        return None
    matches.sort(key=lambda line: (len(normalize_name(line.name)), line.name))
    chosen = matches[0]
    cart.lines.remove(chosen)
    return chosen


def clear_cart(cart: ShoppingCart) -> None:
    cart.lines.clear()


def replace_with_product(cart: ShoppingCart, key: str, product) -> CartLine | None:
    """Swap one saved line for a catalog product and keep the quantity."""
    old = find_by_key(cart, key)
    if old is None:
        return None
    quantity = old.quantity
    cart.lines.remove(old)
    return add_product(cart, product, quantity=quantity)


def summarize(cart: ShoppingCart) -> dict:
    total = sum(int(line.quantity) for line in cart.lines)
    certified = sum(int(line.quantity) for line in cart.lines if line.certified)
    weighted = [
        (int(line.score), int(line.quantity))
        for line in cart.lines
        if line.score is not None
    ]
    average = None
    if weighted:
        weight = sum(qty for _score, qty in weighted)
        average = int(round(sum(score * qty for score, qty in weighted) / weight))
    return {
        "total_items": total,
        "certified_count": certified,
        "average_score": average,
        "lines": len(cart.lines),
    }


def summary_line(cart: ShoppingCart) -> str:
    stats = summarize(cart)
    count = stats["total_items"]
    noun = "item" if count == 1 else "items"
    if stats["average_score"] is None:
        average = "no score yet"
    else:
        average = f"average score {stats['average_score']}"
    return f"{count} {noun} · {stats['certified_count']} Certified · {average}"


def _aisle_sort(aisle: str) -> tuple:
    if aisle in GROUP_ORDER:
        return (GROUP_ORDER.index(aisle), aisle)
    return (len(GROUP_ORDER), aisle)


def grouped_lines(cart: ShoppingCart) -> list[tuple[str, list[CartLine]]]:
    buckets: dict[str, list[CartLine]] = {}
    for line in cart.lines:
        aisle = line.aisle or "pantry or seasonings"
        buckets.setdefault(aisle, []).append(line)
    ordered = sorted(buckets, key=_aisle_sort)
    return [(aisle, buckets[aisle]) for aisle in ordered]


def export_text(cart: ShoppingCart) -> str:
    rows = ["PureCart shopping list", ""]
    if not cart.lines:
        rows.append("Nothing saved yet.")
        rows.append("")
    else:
        for aisle, group in grouped_lines(cart):
            rows.append(aisle.capitalize())
            for line in group:
                badge = "Certified" if line.certified else "Not certified"
                score = "no score" if line.score is None else f"score {line.score}"
                brand = f" ({line.brand})" if line.brand else ""
                rows.append(f"- {line.name}{brand} × {line.quantity} — {score}, {badge}")
            rows.append("")
    rows.append("Not medical advice.")
    return "\n".join(rows).rstrip() + "\n"


def export_csv(cart: ShoppingCart) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        ["aisle", "product", "brand", "quantity", "score", "certified", "barcode", "kind"]
    )
    for aisle, group in grouped_lines(cart):
        for line in group:
            writer.writerow(
                [
                    aisle,
                    line.name,
                    line.brand,
                    line.quantity,
                    "" if line.score is None else line.score,
                    "yes" if line.certified else "no",
                    line.barcode,
                    line.kind,
                ]
            )
    return buffer.getvalue()


def cart_snapshot(cart: ShoppingCart | None) -> list[dict]:
    if cart is None:
        return []
    rows = []
    for line in cart.lines:
        rows.append(
            {
                "name": line.name,
                "brand": line.brand,
                "barcode": line.barcode,
                "quantity": line.quantity,
                "score": line.score,
                "certified": line.certified,
                "aisle": line.aisle,
                "kind": line.kind,
            }
        )
    return rows


def line_to_card(line: CartLine) -> Card:
    macros = line.macros
    return Card(
        id=line.barcode or line.key,
        name=line.name,
        brand=line.brand,
        ingredients=line.ingredients,
        group=line.aisle,
        category=line.category,
        score=0 if line.score is None else int(line.score),
        color=line.color or "yellow",
        certified=line.certified,
        macros=MacroView(
            serving=macros.serving,
            calories=macros.calories,
            protein_g=macros.protein_g,
            carbs_g=macros.carbs_g,
            fat_g=macros.fat_g,
            fiber_g=macros.fiber_g,
            sugar_g=macros.sugar_g,
            sodium_mg=macros.sodium_mg,
            source=macros.source or "unavailable",
            source_label="",
        ),
    )


def totals_for_uses(uses: list[tuple[str, float]], cards_by_id: dict) -> MacroTotals:
    """Add per-serving macros in Python. Skip a line when calories are missing."""
    totals = MacroTotals()
    seen = set()
    for item_id, servings in uses:
        card = cards_by_id.get(item_id)
        if card is None:
            continue
        try:
            amount = float(servings)
        except (TypeError, ValueError):
            amount = 1
        amount = min(6.0, max(0.25, amount))
        macros = getattr(card, "macros", None)
        name = getattr(card, "name", item_id)
        if macros is None or macros.calories is None:
            if name not in seen:
                totals.skipped.append(name)
                seen.add(name)
            continue
        totals.counted += 1
        totals.calories += macros.calories * amount
        totals.protein_g += (macros.protein_g or 0) * amount
        totals.carbs_g += (macros.carbs_g or 0) * amount
        totals.fat_g += (macros.fat_g or 0) * amount
    return totals


def hydrate_recipes(model, cards: list[Card]) -> tuple[str, list[RecipeView]]:
    """Keep only recipe lines whose codes are actually in the cart, then sum macros."""
    by_id = {card.id: card for card in cards}
    views = []
    for raw in list(getattr(model, "recipes", []) or [])[:4]:
        uses = []
        for raw_use in getattr(raw, "uses", []) or []:
            code = str(getattr(raw_use, "code", "") or "").strip()
            if code not in by_id:
                continue
            try:
                servings = float(getattr(raw_use, "servings", 1))
            except (TypeError, ValueError):
                servings = 1
            servings = min(6.0, max(0.25, servings))
            uses.append(RecipeUse(id=code, name=by_id[code].name, servings=servings))
        if not uses:
            continue
        try:
            servings_out = int(getattr(raw, "servings", 2) or 2)
        except (TypeError, ValueError):
            servings_out = 2
        steps = [str(step).strip() for step in (getattr(raw, "steps", []) or []) if str(step).strip()]
        views.append(
            RecipeView(
                title=(getattr(raw, "title", "") or "Recipe").strip() or "Recipe",
                servings=max(1, min(12, servings_out)),
                note=(getattr(raw, "note", "") or "").strip(),
                steps=steps[:8],
                uses=uses,
                totals=totals_for_uses([(use.id, use.servings) for use in uses], by_id),
            )
        )
    intro = (getattr(model, "intro", "") or "").strip()
    return intro, views


def looks_like_cart_command(text: str) -> bool:
    """True when the shopper is talking to My Cart, not asking for a new list."""
    raw = text or ""
    if not re.search(r"\bcart\b", raw, re.I):
        return False
    return bool(
        re.search(
            r"\b(?:add|put|throw|remove|delete|take|drop|clear|empty)\b.{0,80}\bcart\b"
            r"|\bcart\b.{0,40}\b(?:add|remove|delete|clear|empty)\b"
            r"|\b(?:what(?:'s| is) in|show|view)(?: my)? cart\b",
            raw,
            re.I | re.S,
        )
    )
