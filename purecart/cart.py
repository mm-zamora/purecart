"""Turn model JSON into cards, and add up a meal plan in Python."""

import re

from purecart.config import GROUP_ORDER
from purecart.explain import template_why
from purecart.ingredients import highlight_ingredient_html
from purecart.preferences import matches_preferences, preference_summary
from purecart.schemas import (
    Card,
    Combo,
    DayPlan,
    GroceryList,
    MacroView,
    MealPlan,
    ModelCart,
    ModelPlan,
    ServingUse,
)
from purecart.scoring import Nutrition, score_product

_MEAL_SLOTS = ("breakfast", "lunch", "dinner", "snacks")


def infer_days(text: str) -> int:
    low = (text or "").lower()
    if re.search(r"\b(two weeks|2 weeks|14 days|fortnight)\b", low):
        return 14
    match = re.search(r"\b(\d+)\s*days?\b", low)
    if match:
        return max(3, min(14, int(match.group(1))))
    if re.search(r"\b(one week|a week|1 week|7 days)\b", low):
        return 7
    if re.search(r"\b(week)\b", low):
        return 7
    return 14


def window_phrase(days: int) -> str:
    if days == 14:
        return "2-week"
    if days == 7:
        return "1-week"
    return f"{days}-day"


def plan_question(days: int) -> str:
    return f"Want me to turn this into a {window_phrase(days)} meal plan?"


def _user_text(messages: list[dict]) -> str:
    return "\n".join(
        message.get("content", "")
        for message in messages
        if message.get("role") == "user"
    )


def wants_vegan(text: str) -> bool:
    return bool(re.search(r"\bvegan\b", text, re.I)) and not re.search(
        r"\bnot vegan\b", text, re.I
    )


def wants_vegetarian(text: str) -> bool:
    if wants_vegan(text):
        return False
    return bool(re.search(r"\bvegetarian\b", text, re.I)) and not re.search(
        r"\bnot vegetarian\b", text, re.I
    )


def violates_diet(product, text: str) -> bool:
    blob = f"{product.name} {product.ingredients}"
    if wants_vegan(text):
        if product.is_meat:
            return True
        if product.item_type == "dairy" and "plant" not in product.category:
            return True
        if re.search(r"\b(honey|eggs?)\b", blob, re.I):
            return True
        return False
    if wants_vegetarian(text) and product.is_meat:
        return True
    return False


def _clip(text: str, limit: int) -> str:
    text = re.sub(r"\s+", " ", (text or "")).strip()
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def clean_macros(fields: dict, serving: str = "") -> MacroView | None:
    """Keep a per-serving estimate only when the calorie number is plausible."""
    def num(name):
        value = fields.get(name)
        if value is None or value == "":
            return None
        try:
            value = float(value)
        except (TypeError, ValueError):
            return None
        if value < 0:
            return None
        return value

    calories = num("calories")
    # Zero is not a real serving. Sparkling water from Open Food Facts can be
    # zero; an estimate of 0 just means the number was left blank.
    if calories is None or calories <= 0 or calories > 1800:
        return None
    return MacroView(
        serving=_clip(serving or fields.get("serving") or "", 80),
        calories=calories,
        protein_g=num("protein_g"),
        carbs_g=num("carbs_g"),
        fat_g=num("fat_g"),
        fiber_g=num("fiber_g"),
        sugar_g=num("sugar_g"),
        sodium_mg=num("sodium_mg"),
        source="estimate",
        source_label="Estimate",
    )


def _sugar_line(product) -> str:
    parts = []
    if product.sugars_100g is not None:
        parts.append(f"{product.sugars_100g:.1f} g sugar per 100 g")
    if product.added_sugars_100g is not None:
        parts.append(f"{product.added_sugars_100g:.1f} g added sugar per 100 g")
    if not parts:
        return product.score.sugar_basis
    return "Open Food Facts: " + ", ".join(parts) + "."


def view_from_facts(facts) -> MacroView:
    return MacroView(
        serving=facts.serving,
        calories=facts.calories,
        protein_g=facts.protein_g,
        carbs_g=facts.carbs_g,
        fat_g=facts.fat_g,
        fiber_g=facts.fiber_g,
        sugar_g=facts.sugar_g,
        sodium_mg=facts.sodium_mg,
        source=facts.source,
        source_label=facts.source_label,
        source_url=facts.source_url,
    )


def _macro_line(macros: MacroView | None, fallback: str) -> str:
    if macros is None or macros.calories is None:
        return fallback
    if macros.source == "open_food_facts":
        return ""
    if macros.source == "published":
        name = macros.source_label.replace("Published by ", "")
        return f"From {name} nutrition info."
    if macros.source == "web":
        return "Web source."
    return "Grok estimate."


def card_from_product(product, *, quantity="", reason="", why="", macros=None) -> Card:
    score = product.score
    if not why:
        why = template_why(
            product.name, score.total, score.certified, score.disqualifiers, score.sugar_basis
        )
    if macros is None and getattr(product, "facts", None) is not None:
        macros = view_from_facts(product.facts)
    if macros is None:
        macros = MacroView()
    macro_line = _macro_line(macros, score.macro_basis)
    confidence = score.confidence
    source = macros.source_label or "Open Food Facts"
    if confidence == "low" and macros.source != "open_food_facts":
        source += " · low confidence, the ingredient list looks incomplete"
    return Card(
        id=product.code,
        name=product.name,
        brand=product.brand,
        ingredients=product.ingredients,
        ingredients_html=highlight_ingredient_html(product.score.report),
        group=product.group,
        category=product.category,
        quantity=_clip(quantity, 80),
        reason=_clip(reason, 220),
        why=_clip(why, 600),
        score=score.total,
        color=score.color,
        certified=score.certified,
        disqualifiers=list(score.disqualifiers),
        macros=macros,
        sugar_line=_sugar_line(product),
        macro_line=macro_line,
        confidence=confidence,
        source_label=source,
        data_source="open_food_facts",
    )


def card_from_estimate(
    *,
    name: str,
    brand: str,
    ingredients: str,
    why: str,
    item_type: str,
    macros: MacroView | None,
    rubric: str,
    tip: str = "",
    tip_ingredients: str = "",
    tip_macros: MacroView | None = None,
    card_id: str = "",
) -> Card:
    nutrition = None
    if macros is not None and macros.calories is not None:
        nutrition = Nutrition(
            serving=macros.serving,
            calories=macros.calories,
            protein_g=macros.protein_g,
            carbs_g=macros.carbs_g,
            fat_g=macros.fat_g,
            fiber_g=macros.fiber_g,
            sugar_g=macros.sugar_g,
            sodium_mg=macros.sodium_mg,
            source=_scoring_source(macros.source),
        )
    scored = score_product(
        ingredients,
        nutrition=nutrition,
        item_type=item_type or "meal",
        name=name,
        rubric=rubric,
        reliable=True,
    )
    confidence = "low" if scored.confidence == "low" or not ingredients.strip() else "medium"
    if not why:
        why = template_why(name, scored.total, scored.certified, scored.disqualifiers, scored.sugar_basis)
    tip_score = None
    tip_color = ""
    tip_delta = ""
    if tip_ingredients.strip():
        tip_nutrition = None
        if tip_macros is not None:
            tip_nutrition = Nutrition(
                serving=tip_macros.serving,
                calories=tip_macros.calories,
                protein_g=tip_macros.protein_g,
                carbs_g=tip_macros.carbs_g,
                fat_g=tip_macros.fat_g,
                fiber_g=tip_macros.fiber_g,
                sugar_g=tip_macros.sugar_g,
                sodium_mg=tip_macros.sodium_mg,
                source=_scoring_source(tip_macros.source),
            )
        tipped = score_product(
            tip_ingredients,
            nutrition=tip_nutrition,
            item_type=item_type or "meal",
            name=name,
            rubric=rubric,
        )
        tip_score = tipped.total
        tip_color = tipped.color
        tip_delta = macro_delta(macros, tip_macros)
    return Card(
        id=card_id or _slug(name),
        name=name or "Menu item",
        brand=brand,
        ingredients=ingredients,
        ingredients_html=highlight_ingredient_html(scored.report),
        group="",
        quantity="",
        reason="",
        why=_clip(why, 600),
        score=scored.total,
        color=scored.color,
        certified=scored.certified,
        disqualifiers=list(scored.disqualifiers),
        macros=macros or MacroView(source="estimate", source_label="Estimate"),
        sugar_line=scored.sugar_basis,
        macro_line=_macro_line(macros, "Grok estimate."),
        confidence=confidence,
        source_label=(macros.source_label if macros and macros.source_label else "Estimate"),
        tip=_clip(tip, 240),
        tip_score=tip_score,
        tip_color=tip_color,
        tip_macros=tip_macros,
        tip_delta=tip_delta,
        data_source=(
            macros.source
            if macros and macros.source in {"published", "web", "open_food_facts"}
            else "estimate"
        ),
    )


def _scoring_source(source: str) -> str:
    if source == "estimate":
        return "ai_estimate"
    return source or "ai_estimate"


def macro_delta(before: MacroView | None, after: MacroView | None) -> str:
    if before is None or after is None:
        return ""
    pieces = []
    for attr, label, places in (
        ("calories", "calories", 0),
        ("protein_g", "g protein", 0),
        ("carbs_g", "g carbs", 0),
        ("fat_g", "g fat", 0),
        ("sugar_g", "g sugar", 0),
        ("sodium_mg", "mg sodium", 0),
        ("fiber_g", "g fiber", 0),
    ):
        left, right = getattr(before, attr), getattr(after, attr)
        if left is None or right is None:
            continue
        diff = right - left
        if abs(diff) < 0.5:
            continue
        number = f"{diff:+.{places}f}"
        pieces.append(f"{number} {label}")
    if not pieces:
        return ""
    return "Estimated change if you do that: " + ", ".join(pieces) + "."


def _slug(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug or "item"


def hydrate_cart(
    model: ModelCart,
    catalog,
    user_text: str,
    store: str | None,
    days: int,
    preferences: list[str] | None = None,
) -> GroceryList:
    """Keep only real, certified products. Drop anything the diet asked to skip."""
    prefs = list(preferences or [])
    items = []
    seen = set()
    per_group = {group: 0 for group in GROUP_ORDER}
    for raw in model.items:
        product = catalog.get(raw.code)
        if product is None or product.code in seen:
            continue
        if not product.score.certified or not product.reliable:
            continue
        if violates_diet(product, user_text):
            continue
        if prefs and not matches_preferences(product, prefs):
            continue
        if per_group.get(product.group, 0) >= 3:
            continue
        macros = view_from_facts(product.facts) if product.facts is not None else clean_macros(raw.model_dump(), raw.serving)
        why = raw.why.strip() or template_why(
            product.name,
            product.score.total,
            True,
            [],
            product.score.sugar_basis,
        )
        items.append(
            card_from_product(
                product,
                quantity=raw.quantity,
                reason=raw.reason,
                why=why,
                macros=macros,
            )
        )
        seen.add(product.code)
        per_group[product.group] = per_group.get(product.group, 0) + 1

    items.sort(key=lambda card: (GROUP_ORDER.index(card.group) if card.group in GROUP_ORDER else 99, -card.score))
    kept = {card.id for card in items}
    combos = []
    for combo in model.combos:
        ids = [code for code in combo.codes if code in kept]
        if len(ids) < 2:
            continue
        combos.append(Combo(name=_clip(combo.name, 80) or "Combo", item_ids=ids, note=_clip(combo.note, 200)))
        if len(combos) == 3:
            break

    intro = _clip(model.intro, 400)
    summary = preference_summary(prefs)
    if not intro:
        if items:
            intro = (
                f"Here are {len(items)} PureCart Certified products for about {days} days"
                + (f", leaning toward {store}." if store else ".")
            )
        else:
            intro = "I couldn't find enough certified products for that. Try a broader request."
    if summary and items and summary.lower() not in intro.lower():
        intro = intro.rstrip(".") + f" Filtered for: {summary}."
    return GroceryList(
        intro=intro,
        items=items,
        combos=combos,
        days=days,
        store=store,
        question=plan_question(days) if items else "",
    )


def _uses(raw_uses, allowed: set[str]) -> list[ServingUse]:
    cleaned = []
    for raw in raw_uses:
        if raw.code not in allowed:
            continue
        try:
            servings = float(raw.servings)
        except (TypeError, ValueError):
            servings = 1
        servings = min(3.0, max(0.25, servings))
        cleaned.append(ServingUse(id=raw.code, servings=servings))
    return cleaned


def _copy_uses(uses: list[ServingUse]) -> list[ServingUse]:
    return [ServingUse(id=use.id, servings=use.servings) for use in uses]


def hydrate_plan(model: ModelPlan, cards: list[Card], days: int | None = None) -> MealPlan:
    allowed = {card.id for card in cards}
    built = []
    for raw in model.days[:14]:
        try:
            number = int(raw.day)
        except (TypeError, ValueError):
            number = len(built) + 1
        title = _clip(raw.title, 40) or f"Day {number}"
        built.append(
            DayPlan(
                day=number,
                title=title,
                breakfast=_uses(raw.breakfast, allowed),
                lunch=_uses(raw.lunch, allowed),
                dinner=_uses(raw.dinner, allowed),
                snacks=_uses(raw.snacks, allowed),
                note=_clip(raw.note, 200),
            )
        )
    # A two-week request only asks the model for one week. Repeat that week
    # so the list stays short enough to come back, and total each day here.
    target = days if days and days > 0 else 0
    if target > len(built) and built:
        seed = list(built)
        while len(built) < min(target, 14):
            src = seed[len(built) % len(seed)]
            number = len(built) + 1
            built.append(
                DayPlan(
                    day=number,
                    title=f"Day {number}",
                    breakfast=_copy_uses(src.breakfast),
                    lunch=_copy_uses(src.lunch),
                    dinner=_copy_uses(src.dinner),
                    snacks=_copy_uses(src.snacks),
                    note=src.note,
                )
            )
    return MealPlan(days=built)


def plan_from_list(grocery: GroceryList) -> MealPlan:
    """A week of meals from the list itself, repeated if they asked for longer.

    Used when the assistant does not come back with a plan. Totals are still
    computed later from these servings.
    """
    by_group: dict[str, list] = {}
    for item in grocery.items:
        by_group.setdefault(item.group, []).append(item)

    def take(group: str, index: int, skip: set[str]) -> list[ServingUse]:
        choices = [item for item in by_group.get(group, []) if item.id not in skip]
        if not choices:
            return []
        chosen = choices[index % len(choices)]
        skip.add(chosen.id)
        return [ServingUse(id=chosen.id, servings=1)]

    target = min(14, grocery.days or 7)
    planned = []
    for index in range(target):
        used: set[str] = set()
        planned.append(
            DayPlan(
                day=index + 1,
                title=f"Day {index + 1}",
                breakfast=take("grains and carbs", index, used) + take("dairy or alternatives", index, used),
                lunch=take("proteins", index, used) + take("produce", index, used),
                dinner=take("proteins", index + 1, used) + take("grains and carbs", index + 1, used),
                snacks=take("snacks", index, used) or take("produce", index + 1, used),
                note="Arranged from the list.",
            )
        )
    return MealPlan(days=planned)


class DayTotals:
    def __init__(self, calories, protein_g, carbs_g, fat_g, estimated, skipped):
        self.calories = calories
        self.protein_g = protein_g
        self.carbs_g = carbs_g
        self.fat_g = fat_g
        self.estimated = estimated
        self.skipped = skipped

    @property
    def caption(self) -> str:
        if self.calories == 0 and self.skipped:
            return "No per-serving estimates to add up for this day."
        label = "AI estimates, added up in the app" if self.estimated else "Added up from the item numbers"
        text = (
            f"{self.calories:.0f} kcal · {self.protein_g:.0f} g protein · "
            f"{self.carbs_g:.0f} g carbs · {self.fat_g:.0f} g fat. {label}."
        )
        if self.skipped:
            text += " Skipped " + ", ".join(self.skipped) + " (no calorie estimate)."
        return text


def daily_totals(day: DayPlan, cards_by_id: dict[str, Card]) -> DayTotals:
    calories = protein = carbs = fat = 0.0
    estimated = False
    skipped = []
    seen_skip = set()
    for slot in _MEAL_SLOTS:
        for use in getattr(day, slot):
            card = cards_by_id.get(use.id)
            if card is None:
                continue
            macros = card.macros
            if macros is None or macros.calories is None:
                if card.name not in seen_skip:
                    skipped.append(card.name)
                    seen_skip.add(card.name)
                continue
            servings = min(3.0, max(0.25, float(use.servings or 1)))
            calories += macros.calories * servings
            protein += (macros.protein_g or 0) * servings
            carbs += (macros.carbs_g or 0) * servings
            fat += (macros.fat_g or 0) * servings
            if macros.source in {"ai_estimate", "estimate"}:
                estimated = True
    return DayTotals(calories, protein, carbs, fat, estimated, skipped)


def remove_item(grocery: GroceryList, plan: MealPlan | None, item_id: str):
    grocery.items = [item for item in grocery.items if item.id != item_id]
    for combo in grocery.combos:
        combo.item_ids = [code for code in combo.item_ids if code != item_id]
    grocery.combos = [combo for combo in grocery.combos if len(combo.item_ids) >= 2]
    if plan is not None:
        for day in plan.days:
            for slot in _MEAL_SLOTS:
                uses = [use for use in getattr(day, slot) if use.id != item_id]
                setattr(day, slot, uses)
    return grocery, plan


def swap_item(grocery: GroceryList, plan: MealPlan | None, old_id: str, product) -> None:
    """Replace one list row with another catalog product. The plan follows the id."""
    macros = None
    for index, card in enumerate(grocery.items):
        if card.id != old_id:
            continue
        macros = card.macros if card.macros and card.macros.calories is not None else None
        replacement = card_from_product(
            product,
            quantity=card.quantity,
            reason="Swapped in as a cleaner certified option.",
            macros=macros,
        )
        grocery.items[index] = replacement
        break
    for combo in grocery.combos:
        combo.item_ids = [product.code if code == old_id else code for code in combo.item_ids]
    if plan is not None:
        for day in plan.days:
            for slot in _MEAL_SLOTS:
                for use in getattr(day, slot):
                    if use.id == old_id:
                        use.id = product.code


def fast_food_note() -> str:
    return (
        "Scores on this page use a fast-food rubric, so processing counts less "
        "and the plate's protein, sugar, and sodium count more. Compare them "
        "inside this restaurant, not against a bag of oats. "
        "Numbers come from the chain's published nutrition when a source is found, "
        "and are marked Estimate when they are not."
    )


