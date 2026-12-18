"""A short tool-calling loop. Python still owns the score and the totals."""

import json

from pydantic import ValidationError

from purecart.grok_client import GrokError, assistant_dict, parse_model
from purecart.my_cart import cart_snapshot
from purecart.preferences import preference_summary
from purecart.retrieval import mentioned_store
from purecart.schemas import (
    ModelCart,
    ModelCartReply,
    ModelCheck,
    ModelExplain,
    ModelFastFood,
    ModelPlan,
    ModelRecipes,
)
from purecart.tools import ToolKit, tools_for

_SYSTEM = """You are PureCart, a grocery helper for someone trying to eat a little cleaner.

Use the tools for anything about a packaged product. Do not invent barcodes.
Never invent a PureCart score. The score comes back from the tools, and the app computes it again.
If search_products has no real match, say the item is an estimate.
Prefer certified products for a grocery list.
My Cart is the shopper's saved list. Change it only with add_to_cart, remove_from_cart,
or clear_cart, and only when those tools are available.
Write plain sentences. Do not give medical advice.
When you are finished with tools, reply with one JSON object and no other text.
"""


class Agent:
    def __init__(self, client, index, knowledge):
        self.client = client
        self.tools = ToolKit(index, knowledge)

    def grocery(
        self,
        history: list[dict],
        store: str | None,
        days: int,
        preferences: list[str] | None = None,
        saved_cart: list[dict] | None = None,
    ) -> ModelCart:
        store_line = store or "no store named"
        prefs = preference_summary(preferences or [])
        pref_line = f" Dietary preferences: {prefs}." if prefs else ""
        saved_line = ""
        if saved_cart:
            saved_line = (
                " The shopper already saved these in My Cart, which is separate from "
                "the list you are building: "
                + json.dumps(saved_cart)
                + ". Do not add or remove My Cart items in this step."
            )
        instructions = (
            f"Build a grocery list from the conversation. Store to prefer: {store_line}. "
            f"Time window: {days} days.{pref_line}{saved_line} "
            "Call search_products with certified_only true for each kind of food you need "
            "(proteins, produce, grains, dairy or alternatives, snacks, drinks, pantry). "
            "The dataset is packaged food, so produce will mostly be frozen vegetables, "
            "dried fruit, or applesauce. "
            "Prefer products that fit the dietary preferences. "
            "Reply with JSON: "
            '{"intro": "one or two sentences", "items": [{"code": "barcode from the tool", '
            '"quantity": "amount for the whole window", "reason": "short reason", '
            '"why": "two sentences", "serving": "typical serving", '
            '"calories": 0, "protein_g": 0, "carbs_g": 0, "fat_g": 0, '
            '"fiber_g": 0, "sugar_g": 0, "sodium_mg": 0}], '
            '"combos": [{"name": "meal name", "codes": ["barcode", "barcode"], "note": "one line"}]}. '
            "Only use codes the tool returned. Two or three combos, using only those codes. "
            "Do not invent calories or macros. The app attaches Open Food Facts nutrition "
            "when it has it. Do not include a score field."
        )
        return self._run(history, instructions, ModelCart)

    def meal_plan(self, history: list[dict], cards, days: int) -> ModelPlan:
        catalog = [
            {"code": card.id, "name": card.name, "group": card.group, "quantity": card.quantity}
            for card in cards
        ]
        instructions = (
            f"Turn the current grocery list into a {days}-day plan. Use only these products: "
            + json.dumps(catalog)
            + ". Each day needs breakfast, lunch, dinner, and snacks. "
            "Reply with JSON: "
            '{"days": [{"day": 1, "title": "Day 1", "breakfast": [{"code": "barcode", "servings": 1}], '
            '"lunch": [], "dinner": [], "snacks": [], "note": "optional"}]} . '
            "Servings are floats between 0.25 and 3. Do not add products that are not in the list. "
            "Do not compute daily calorie totals. The app adds those up."
        )
        return self._run(history, instructions, ModelPlan)

    def cart_command(self, history: list[dict]) -> str:
        """Add, remove, or describe My Cart. The tools mutate the cart object."""
        snapshot = cart_snapshot(self.tools.cart)
        instructions = (
            "The shopper is talking about My Cart, the saved shopping cart. "
            "It is separate from any suggested grocery list. "
            f"Current My Cart: {json.dumps(snapshot)}. "
            "If they want to add something, call search_products, then add_to_cart "
            "with the barcode the tool returned. If they only give a name, add_to_cart "
            "can search too. If they want to remove something, call remove_from_cart "
            "with the name or brand they used, such as Skippy. "
            "If they want the cart emptied, call clear_cart. "
            "If they ask what is in the cart, call view_cart. "
            "Do not invent barcodes. Do not change the PureCart score. "
            'Reply with JSON: {"reply": "one or two sentences saying what changed"}.'
        )
        self.tools.cart_tools = True
        try:
            parsed = self._run(history, instructions, ModelCartReply, include_cart=True)
        finally:
            self.tools.cart_tools = False
        reply = (parsed.reply or "").strip()
        return reply or "Updated My Cart."

    def recipes(self, history: list[dict], cards) -> ModelRecipes:
        catalog = [
            {"code": card.id, "name": card.name, "aisle": card.group}
            for card in cards
        ]
        instructions = (
            "Write 2 or 3 simple recipes that use what is already in My Cart. "
            "Use only these products: "
            + json.dumps(catalog)
            + ". Reply with JSON: "
            '{"intro": "one sentence", "recipes": [{"title": "", "servings": 2, '
            '"note": "", "steps": ["short step"], "uses": [{"code": "the code above", '
            '"servings": 1}]}]}. '
            "Do not invent products. Do not compute calorie totals. The app adds those up."
        )
        return self._run(history, instructions, ModelRecipes)

    def explain_product(self, product, history: list[dict]) -> ModelExplain:
        flags = ", ".join(product.score.disqualifiers) or "none"
        instructions = (
            f"Explain this product, which is already chosen: {product.name} ({product.brand}), "
            f"code {product.code}. Score {product.score.total}, certified {product.score.certified}. "
            f"Blocked additives: {flags}. Ingredients: {product.ingredients[:500]}. "
            "Call get_additive_info for anything flagged before you write. "
            "Reply with JSON: "
            '{"why": "two or three sentences using only these facts", "serving": "typical serving", '
            '"calories": 0, "protein_g": 0, "carbs_g": 0, "fat_g": 0, "fiber_g": 0, '
            '"sugar_g": 0, "sodium_mg": 0}. '
            "Do not change the score. Omit macros you are not willing to estimate."
        )
        return self._run(history, instructions, ModelExplain)

    def estimate_product(self, query: str, history: list[dict]) -> ModelCheck:
        instructions = (
            f"The shopper asked about: {query}. search_products did not find a clear packaged match, "
            "so this is a restaurant item or something outside the dataset. "
            "Call search_products once in case a packaged product does match. If it does, use that "
            "product's name, brand, and ingredients and set them from the tool. "
            "If nothing matches, estimate the ingredient list and per-serving macros from what you know, "
            "and call score_ingredients with rubric grocery before you answer. "
            "Reply with JSON: "
            '{"name": "", "brand": "", "ingredients": "", "why": "two or three sentences", '
            '"serving": "", "item_type": "meal", "calories": 0, "protein_g": 0, "carbs_g": 0, '
            '"fat_g": 0, "fiber_g": 0, "sugar_g": 0, "sodium_mg": 0, "confidence": "medium", '
            '"alternatives": [{"name": "", "brand": "", "ingredients": "", "why": ""}]} . '
            "Offer one to three cleaner alternatives. Do not include a score field."
        )
        return self._run(history, instructions, ModelCheck)

    def fast_food(self, restaurant: str, history: list[dict]) -> ModelFastFood:
        instructions = (
            f"Suggest 4 realistic orders at {restaurant} for someone trying to eat better. "
            "There is no restaurant dataset. These are estimates. "
            "Skip novelty items and plain lettuce-only orders that nobody would actually buy. "
            "For each order, list the main ingredients clearly by name (e.g. steak, black beans, guacamole, romaine lettuce) so they can be matched to published nutrition. "
            "For each order, call score_ingredients with rubric fast_food. "
            "Include a customization tip such as skipping a sauce. "
            "You may leave calories empty. Local data or a separate search fills published nutrition when possible, "
            "and an unsourced number is labeled an estimate. "
            "Reply with JSON: "
            '{"restaurant": "", "note": "one sentence saying these are estimates", '
            '"orders": [{"name": "", "ingredients": "", "why": "two sentences", "serving": "", '
            '"item_type": "meal", "calories": 0, "protein_g": 0, "carbs_g": 0, "fat_g": 0, '
            '"fiber_g": 0, "sugar_g": 0, "sodium_mg": 0, "tip": "skip the sauce", '
            '"tip_ingredients": "", "tip_calories": 0, "tip_protein_g": 0, "tip_carbs_g": 0, '
            '"tip_fat_g": 0, "tip_fiber_g": 0, "tip_sugar_g": 0, "tip_sodium_mg": 0, '
            '"confidence": "medium"}]} . '
            "Do not include a score field."
        )
        return self._run(history, instructions, ModelFastFood)

    def _run(self, history, instructions: str, schema, *, include_cart: bool = False):
        messages = [{"role": "system", "content": _SYSTEM}, {"role": "user", "content": instructions}]
        offered = tools_for(include_cart)
        for message in history[-8:]:
            role = message.get("role")
            content = message.get("content")
            if role in {"user", "assistant"} and content:
                messages.append({"role": role, "content": content})

        for _ in range(4):
            reply = self.client.complete(messages, tools=offered, json_mode=False)
            if not reply.tool_calls:
                return self._parse(messages, reply, schema)
            messages.append(assistant_dict(reply))
            for call in reply.tool_calls:
                payload = self.tools.call(call.name, call.arguments)
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call.id,
                        "content": json.dumps(payload),
                    }
                )

        messages.append(
            {
                "role": "user",
                "content": "Stop using tools and reply with the JSON object only.",
            }
        )
        reply = self.client.complete(messages, tools=None, json_mode=True)
        return self._parse(messages, reply, schema)

    def _parse(self, messages, reply, schema):
        try:
            return parse_model(reply, schema)
        except (ValueError, ValidationError, json.JSONDecodeError):
            messages.append(assistant_dict(reply))
            messages.append(
                {
                    "role": "user",
                    "content": "That was not valid JSON for the schema. Reply again with only one JSON object.",
                }
            )
            second = self.client.complete(messages, tools=None, json_mode=True)
            try:
                return parse_model(second, schema)
            except (ValueError, ValidationError, json.JSONDecodeError) as exc:
                raise GrokError(
                    "Grok sent a reply I couldn't read. Try rephrasing your request."
                ) from exc


def store_from_history(history: list[dict]) -> str | None:
    text = "\n".join(message.get("content", "") for message in history if message.get("role") == "user")
    return mentioned_store(text)
