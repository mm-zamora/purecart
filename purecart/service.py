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
    plan_from_list,
    view_from_facts,
    violates_diet,
    wants_vegan,
    wants_vegetarian,
)
from purecart.fallback_orders import local_fast_food
from purecart.fast_food_db import find_chain, match_ingredients, sum_macros
from purecart.grok_client import GrokError, MissingKeyError
from purecart.my_cart import hydrate_recipes, line_to_card
from purecart.nutrition import OffClient, chain_match
from purecart.preferences import matches_preferences
from purecart.published import match_item, published_nutrition
from purecart.retrieval import tokens
from purecart.schemas import CheckResult, FastFoodResult, MealPlan, ModelCheck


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
    def __init__(self, catalog, index, knowledge, client=None, off=None):
        self.catalog = catalog
        self.index = index
        self.knowledge = knowledge
        self.client = client
        self.off = off if off is not None else OffClient()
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

        outside = self._from_off_search(query)
        if outside is not None:
            return outside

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
        return self._from_estimate(estimated, query)

    def _known_product(self, product, history) -> CheckResult:
        # Show the dataset card immediately. A template explains the score;
        # waiting on a written reply was leaving the page blank when Grok stalled.
        del history
        macros = self._facts_for_product(product)
        card = card_from_product(product, macros=macros)
        alternatives = [
            card_from_product(other) for other in self.index.alternatives(product, limit=3)
        ]
        return CheckResult(kind="card", card=card, alternatives=alternatives)

    def _from_estimate(self, estimated: ModelCheck, query: str) -> CheckResult:
        if not (estimated.ingredients or "").strip() and not estimated.name:
            return CheckResult(
                kind="missing",
                message="I couldn't find that, and I don't have a confident estimate either.",
            )
        macros = self._menu_or_estimate(
            estimated.brand or query,
            estimated.name or query,
            clean_macros(estimated.model_dump(), estimated.serving),
        )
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

    def build_cart(
        self,
        history: list[dict],
        preferences: list[str] | None = None,
        saved_cart: list[dict] | None = None,
    ):
        if self.agent is None:
            raise MissingKeyError()
        text = _user_text(history)
        days = infer_days(text)
        store = store_from_history(history)
        prefs = list(preferences or [])
        grocery = None
        try:
            model = self.agent.grocery(
                history, store, days, preferences=prefs, saved_cart=saved_cart
            )
            grocery = hydrate_cart(model, self.catalog, text, store, days, preferences=prefs)
            self._fill_nutrition(grocery)
        except MissingKeyError:
            raise
        except GrokError:
            grocery = None
        if grocery is None or not grocery.items:
            grocery = self._fallback_cart(text, store, days, prefs)
        # Text-based vegan/vegetarian still mentioned if present and not already covered
        if wants_vegan(text) or wants_vegetarian(text):
            if grocery.items and "vegetarian" not in grocery.intro.lower() and "vegan" not in grocery.intro.lower():
                label = "vegan" if wants_vegan(text) else "vegetarian"
                grocery.intro = grocery.intro.rstrip(".") + f" Filtered to {label} items."
        return grocery

    def build_plan(self, grocery, history: list[dict]):
        if self.agent is None:
            raise MissingKeyError()
        if not grocery.items:
            raise GrokError("Add a few items to the list before building a plan.")
        try:
            model = self.agent.meal_plan(history, grocery.items, grocery.days)
            plan = hydrate_plan(model, grocery.items, days=grocery.days)
        except MissingKeyError:
            raise
        except GrokError:
            plan = MealPlan(days=[])
        if not plan.days:
            plan = plan_from_list(grocery)
        return plan

    def apply_cart_command(self, history: list[dict], cart) -> str:
        """Natural-language add and remove. Mutates `cart` through the tools."""
        if self.agent is None:
            raise MissingKeyError()
        self.agent.tools.cart = cart
        return self.agent.cart_command(history)

    def certified_alternative(self, line):
        """Best PureCart Certified dataset swap for one saved line, or None."""
        product = self.catalog.get(line.barcode) if getattr(line, "barcode", "") else None
        if product is not None:
            for hit in self.index.alternatives(product, limit=3):
                if hit.score.certified and hit.code != product.code:
                    return hit
        query = f"{getattr(line, 'brand', '')} {getattr(line, 'name', '')}".strip()
        if not query:
            return None
        for hit in self.index.search(query, limit=8, certified_only=True):
            if not hit.score.certified:
                continue
            if getattr(line, "barcode", "") and hit.code == line.barcode:
                continue
            return hit
        return None

    def plan_from_saved_cart(self, cart, history: list[dict] | None = None, days: int = 3):
        if self.agent is None:
            raise MissingKeyError()
        cards = [line_to_card(line) for line in cart.lines]
        if not cards:
            raise GrokError("Add a few items to My Cart before building a plan.")
        history = history or [{"role": "user", "content": "Plan meals from what is in my cart."}]
        try:
            model = self.agent.meal_plan(history, cards, max(1, min(7, int(days))))
            plan = hydrate_plan(model, cards, days=days)
        except MissingKeyError:
            raise
        except GrokError:
            plan = MealPlan(days=[])
        if not plan.days:
            from purecart.schemas import GroceryList

            plan = plan_from_list(GroceryList(items=cards, days=max(1, min(14, int(days)))))
        return cards, plan

    def recipes_from_saved_cart(self, cart, history: list[dict] | None = None):
        if self.agent is None:
            raise MissingKeyError()
        cards = [line_to_card(line) for line in cart.lines]
        if not cards:
            raise GrokError("Add a few items to My Cart before writing recipes.")
        history = history or [{"role": "user", "content": "Give me recipes from what is in my cart."}]
        model = self.agent.recipes(history, cards)
        intro, recipes = hydrate_recipes(model, cards)
        if not recipes:
            raise GrokError("Grok sent a reply I couldn't read. Try rephrasing your request.")
        return intro, recipes

    def build_list_recipes(self, grocery, history: list[dict]):
        """Recipes that use only the Smart Cart list, after that list exists."""
        if self.agent is None:
            raise MissingKeyError()
        if not grocery.items:
            raise GrokError("Add a few items to the list before generating recipes.")
        model = self.agent.recipes(history, grocery.items, source="list")
        intro, recipes = hydrate_recipes(model, grocery.items)
        if not recipes:
            raise GrokError("Grok sent a reply I couldn't read. Try again.")
        return intro, recipes

    def find_fast_food(self, query: str, history: list[dict] | None = None) -> FastFoodResult:
        restaurant = (query or "").strip()
        if not restaurant:
            raise GrokError("Type a restaurant name to search its menu.")
        if self.agent is None:
            ready = local_fast_food(restaurant)
            if ready is not None:
                return ready
            raise MissingKeyError()
        try:
            model = self.agent.fast_food(restaurant, history or [])
        except MissingKeyError:
            raise
        except GrokError:
            model = None
        if model is None:
            ready = local_fast_food(restaurant)
            if ready is not None:
                return ready
            raise GrokError("I couldn't put together orders for that restaurant. Try the name of a chain.")
        names = [raw.name for raw in model.orders if raw.name]
        looked = self._menu_table(model.restaurant or restaurant, names)
        chain_data = find_chain(model.restaurant or restaurant)
        orders = []
        for raw in model.orders:
            if not (raw.ingredients or "").strip():
                continue
            # Prefer local ingredient sum for custom builds
            macros = _summed_view(chain_data, raw.ingredients)
            if macros is None:
                found = match_item(looked, raw.name)
                macros = view_from_facts(found) if found else clean_macros(raw.model_dump(), raw.serving)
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
            tip_macros = _summed_view(chain_data, raw.tip_ingredients) if raw.tip_ingredients else None
            if tip_macros is None and raw.tip_ingredients:
                tip_macros = clean_macros(tip_fields, raw.tip_serving)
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
            ready = local_fast_food(restaurant)
            if ready is not None:
                return ready
            note = "I couldn't put together orders for that restaurant. Try the name of a chain."
        return FastFoodResult(
            restaurant=(model.restaurant or restaurant).strip(),
            note=note,
            orders=orders,
        )

    def _fill_nutrition(self, grocery) -> None:
        """Live Open Food Facts lookup for list items the local table does not cover."""
        from purecart.catalog import product_from_fields

        kept = []
        for item in grocery.items:
            if item.macros.source == "open_food_facts" and item.macros.calories is not None:
                kept.append(item)
                continue
            facts = self.off.by_code(item.id)
            product = self.catalog.get(item.id)
            if facts is None or product is None:
                kept.append(item)
                continue
            refreshed = product_from_fields(
                code=product.code,
                name=product.name,
                brand=product.brand,
                category=product.category,
                ingredients=product.ingredients,
                nova=product.nova,
                sugars_100g=product.sugars_100g,
                added_sugars_100g=product.added_sugars_100g,
                quantity=product.quantity,
                scans=product.scans,
                stores=product.stores,
                reliable=product.reliable,
                facts=facts,
            )
            if not refreshed.score.certified:
                continue
            card = card_from_product(
                refreshed,
                quantity=item.quantity,
                reason=item.reason,
                why=item.why,
                macros=view_from_facts(facts),
            )
            kept.append(card)
        grocery.items = kept

    def _fallback_cart(self, text: str, store: str | None, days: int, preferences: list[str]):
        """Certified products from the dataset when the assistant returns nothing."""
        from purecart.schemas import ModelCart, ModelCartItem

        queries = [
            "canned tuna",
            "black beans",
            "frozen broccoli",
            "rolled oats",
            "brown rice",
            "plain greek yogurt",
            "almonds",
            "sparkling water",
            "olive oil",
        ]
        prefs = list(preferences or [])
        if wants_vegan(text) or "vegan" in prefs:
            queries = [query for query in queries if query not in {"canned tuna", "plain greek yogurt"}]
        if wants_vegetarian(text) or "vegetarian" in prefs:
            queries = [query for query in queries if query != "canned tuna"]
        chosen = []
        seen = set()
        for query in queries:
            hits = self.index.search(query, limit=4, certified_only=True, store=store)
            for hit in hits:
                if hit.code in seen or violates_diet(hit, text):
                    continue
                if prefs and not matches_preferences(hit, prefs):
                    continue
                seen.add(hit.code)
                chosen.append(
                    ModelCartItem(
                        code=hit.code,
                        quantity="1",
                        reason="Certified pick from the grocery dataset.",
                        why="",
                    )
                )
                break
            if len(chosen) >= 8:
                break
        grocery = hydrate_cart(
            ModelCart(
                intro="Here are certified products from the grocery dataset for that request.",
                items=chosen,
                combos=[],
            ),
            self.catalog,
            text,
            store,
            days,
            preferences=prefs,
        )
        self._fill_nutrition(grocery)
        return grocery

    def _facts_for_product(self, product):
        if getattr(product, "facts", None) is not None:
            return view_from_facts(product.facts)
        facts = self.off.by_code(product.code)
        return view_from_facts(facts) if facts else None

    def _from_off_search(self, query: str):
        if chain_match(query):
            return None
        try:
            hits = self.off.search(query, limit=5)
        except (TimeoutError, OSError):
            return None
        query_tokens = tokens(query)
        for hit in hits:
            blob = f"{hit['name']} {hit['brand']}".lower()
            if query_tokens and not all(token in blob for token in query_tokens):
                continue
            if not (hit.get("ingredients") or "").strip():
                continue
            card = card_from_estimate(
                name=hit["name"],
                brand=(hit.get("brand") or "").split(",")[0],
                ingredients=hit["ingredients"],
                why="",
                item_type="packaged",
                macros=view_from_facts(hit["facts"]),
                rubric="grocery",
                card_id=hit["code"] or hit["name"],
            )
            return CheckResult(kind="card", card=card)
        return None

    def _menu_table(self, restaurant: str, names: list[str]) -> dict:
        if self.client is None:
            return {}
        try:
            return published_nutrition(self.client, restaurant, names)
        except GrokError:
            return {}
        except Exception:
            return {}

    def _menu_or_estimate(self, restaurant: str, name: str, fallback):
        found = match_item(self._menu_table(restaurant, [name]), name)
        if found is not None:
            return view_from_facts(found)
        return fallback


def _summed_view(chain_data, text: str):
    if not chain_data or not (text or "").strip():
        return None
    matched = match_ingredients(text, chain_data)
    label = chain_data.get("display_name") or "chain"
    summed = sum_macros(
        matched,
        source_url=str(chain_data.get("source_url") or ""),
        source_label=f"Published by {label} (ingredient sum)",
    )
    if summed is None or summed.calories is None:
        return None
    return view_from_facts(summed)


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
