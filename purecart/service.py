"""Page-level operations: search locally, then ask Grok only for the rest."""

from purecart.agent import Agent, store_from_history
from purecart.cart import (
    card_from_estimate,
    card_from_product,
    clean_macros,
    fast_food_note,
    hydrate_cart,
    hydrate_plan,
    infer_days,
    wants_vegan,
    wants_vegetarian,
)
from purecart.grok_client import GrokError, MissingKeyError
from purecart.retrieval import tokens
from purecart.schemas import CheckResult, FastFoodResult, ModelCheck


def _user_text(messages: list[dict]) -> str:
    return "\n".join(
        message.get("content", "") for message in messages if message.get("role") == "user"
    )


def _solid(query: str, hit) -> bool:
    query_tokens = tokens(query)
    if not query_tokens:
        return False
    blob = f"{hit.name} {hit.brand} {hit.category}".lower()
    covered = sum(token in blob for token in query_tokens) / len(query_tokens)
    return covered >= 0.67


class Service:
    def __init__(self, catalog, index, knowledge, client=None):
        self.catalog = catalog
        self.index = index
        self.knowledge = knowledge
        self.client = client
        self.agent = Agent(client, index, knowledge) if client else None

    def check_product(self, query: str, history: list[dict] | None = None) -> CheckResult:
        history = history or []
        query = (query or "").strip()
        if not query:
            return CheckResult(kind="missing", message="Type a product name to look it up.")

        hits = self.index.search(query, limit=8)
        if hits and self.index.is_ambiguous(query, hits):
            choices = _choice_cards(hits, query)
            if len(choices) >= 2:
                return CheckResult(
                    kind="clarify",
                    message="A few products match. Which one do you mean?",
                    choices=choices[:3],
                )

        if hits and _solid(query, hits[0]):
            return self._known_product(hits[0], history)

        if self.agent is None:
            return CheckResult(
                kind="missing",
                message=(
                    "I couldn't find that in the grocery dataset. "
                    "Connect your Grok API key and I can estimate a restaurant item."
                ),
            )

        try:
            estimated = self.agent.estimate_product(query, history)
        except GrokError:
            raise
        return self._from_estimate(estimated)

    def _known_product(self, product, history) -> CheckResult:
        why = ""
        macros = None
        note = ""
        if self.agent is not None:
            try:
                explained = self.agent.explain_product(product, history)
                why = explained.why
                macros = clean_macros(explained.model_dump(), explained.serving)
            except GrokError as exc:
                note = exc.message
        card = card_from_product(product, why=why, macros=macros)
        alternatives = [
            card_from_product(other) for other in self.index.alternatives(product, limit=3)
        ]
        return CheckResult(kind="card", message=note, card=card, alternatives=alternatives)

    def _from_estimate(self, estimated: ModelCheck) -> CheckResult:
        if not (estimated.ingredients or "").strip() and not estimated.name:
            return CheckResult(
                kind="missing",
                message="I couldn't find that, and I don't have a confident estimate either.",
            )
        macros = clean_macros(estimated.model_dump(), estimated.serving)
        card = card_from_estimate(
            name=estimated.name or "Estimated item",
            brand=estimated.brand or "Restaurant",
            ingredients=estimated.ingredients,
            why=estimated.why,
            item_type=estimated.item_type or "meal",
            macros=macros,
            rubric="grocery",
        )
        alternatives = []
        for alt in estimated.alternatives[:3]:
            if not (alt.ingredients or alt.name):
                continue
            alternatives.append(
                card_from_estimate(
                    name=alt.name or "Alternative",
                    brand=alt.brand or card.brand,
                    ingredients=alt.ingredients or alt.name,
                    why=alt.why,
                    item_type=estimated.item_type or "meal",
                    macros=None,
                    rubric="grocery",
                )
            )
        return CheckResult(kind="card", card=card, alternatives=alternatives)

    def build_cart(self, history: list[dict]):
        if self.agent is None:
            raise MissingKeyError()
        text = _user_text(history)
        days = infer_days(text)
        store = store_from_history(history)
        model = self.agent.grocery(history, store, days)
        grocery = hydrate_cart(model, self.catalog, text, store, days)
        if wants_vegan(text) or wants_vegetarian(text):
            # hydrate already filtered. Mention it when the list survived.
            if grocery.items and "vegetarian" not in grocery.intro.lower() and "vegan" not in grocery.intro.lower():
                label = "vegan" if wants_vegan(text) else "vegetarian"
                grocery.intro = grocery.intro.rstrip(".") + f" Filtered to {label} items."
        return grocery

    def build_plan(self, grocery, history: list[dict]):
        if self.agent is None:
            raise MissingKeyError()
        if not grocery.items:
            raise GrokError("Add a few items to the list before building a plan.")
        model = self.agent.meal_plan(history, grocery.items, grocery.days)
        plan = hydrate_plan(model, grocery.items)
        if not plan.days:
            raise GrokError("Grok sent a reply I couldn't read. Try rephrasing your request.")
        return plan

    def find_fast_food(self, query: str, history: list[dict] | None = None) -> FastFoodResult:
        if self.agent is None:
            raise MissingKeyError()
        restaurant = (query or "").strip()
        if not restaurant:
            raise GrokError("Type a restaurant name to search its menu.")
        model = self.agent.fast_food(restaurant, history or [])
        orders = []
        for raw in model.orders:
            if not (raw.ingredients or "").strip():
                continue
            macros = clean_macros(raw.model_dump(), raw.serving)
            tip_fields = {
                "calories": raw.tip_calories,
                "protein_g": raw.tip_protein_g,
                "carbs_g": raw.tip_carbs_g,
                "fat_g": raw.tip_fat_g,
                "fiber_g": raw.tip_fiber_g,
                "sugar_g": raw.tip_sugar_g,
                "sodium_mg": raw.tip_sodium_mg,
                "serving": raw.tip_serving,
            }
            tip_macros = clean_macros(tip_fields, raw.tip_serving) if raw.tip_ingredients else None
            orders.append(
                card_from_estimate(
                    name=raw.name,
                    brand=model.restaurant or restaurant,
                    ingredients=raw.ingredients,
                    why=raw.why,
                    item_type=raw.item_type or "meal",
                    macros=macros,
                    rubric="fast_food",
                    tip=raw.tip,
                    tip_ingredients=raw.tip_ingredients,
                    tip_macros=tip_macros,
                )
            )
        orders.sort(key=lambda card: (-card.score, card.name))
        orders = orders[:5]
        note = (model.note or "").strip() or fast_food_note()
        if not orders:
            note = "I couldn't put together orders for that restaurant. Try the name of a chain."
        return FastFoodResult(
            restaurant=(model.restaurant or restaurant).strip(),
            note=note,
            orders=orders,
        )


def _choice_cards(hits, query: str):
    query_tokens = tokens(query)
    cards = []
    seen = set()
    for hit in hits:
        blob = f"{hit.name} {hit.brand} {hit.category}".lower()
        if query_tokens and not all(token in blob for token in query_tokens):
            continue
        if hit.brand.lower() in seen:
            continue
        seen.add(hit.brand.lower())
        cards.append(card_from_product(hit))
        if len(cards) == 3:
            break
    return cards
