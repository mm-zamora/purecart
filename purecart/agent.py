"""A short tool-calling loop. Python still owns the score and the totals."""

import json

from pydantic import ValidationError

from purecart.grok_client import GrokError, assistant_dict, parse_model
from purecart.retrieval import mentioned_store
from purecart.schemas import (
    ModelCart,
    ModelCheck,
    ModelExplain,
    ModelFastFood,
    ModelPlan,
)
from purecart.tools import TOOLS, ToolKit

_SYSTEM = """You are PureCart, a grocery helper for someone trying to eat a little cleaner.

Use the tools for anything about a packaged product. Do not invent barcodes.
Never invent a PureCart score. The score comes back from the tools, and the app computes it again.
If search_products has no real match, say the item is an estimate.
Prefer certified products for a grocery list.
Write plain sentences. Do not give medical advice.
When you are finished with tools, reply with one JSON object and no other text.
"""


class Agent:
    def __init__(self, client, index, knowledge):
        self.client = client
        self.tools = ToolKit(index, knowledge)

    def grocery(self, history: list[dict], store: str | None, days: int) -> ModelCart:
        store_line = store or "no store named"
        instructions = (
            f"Build a grocery list from the conversation. Store to prefer: {store_line}. "
            f"Time window: {days} days. "
            "Call search_products with certified_only true for each kind of food you need "
            "(proteins, produce, grains, dairy or alternatives, snacks, drinks, pantry). "
            "The dataset is packaged food, so produce will mostly be frozen vegetables, "
            "dried fruit, or applesauce. "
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
        return self._run(history, instructions, ModelCart, timeout=40, max_retries=0)

    def meal_plan(self, history: list[dict], cards, days: int) -> ModelPlan:
        catalog = [
            {"code": card.id, "name": card.name, "group": card.group, "quantity": card.quantity}
            for card in cards
        ]
        # Two weeks is the same week twice. A shorter JSON reply finishes in time.
        ask_for = min(7, days) if days else 7
        instructions = (
            f"Turn the current grocery list into a {ask_for}-day plan. Use only these products: "
            + json.dumps(catalog)
            + ". Each day needs breakfast, lunch, dinner, and snacks. "
            "Reply with JSON: "
            '{"days": [{"day": 1, "title": "Day 1", "breakfast": [{"code": "barcode", "servings": 1}], '
            '"lunch": [], "dinner": [], "snacks": [], "note": "optional"}]} . '
            f"Write at most {ask_for} days. If a longer plan was requested, the app repeats this week. "
            "Servings are floats between 0.25 and 3. Do not add products that are not in the list. "
            "Do not compute daily calorie totals. The app adds those up."
        )
        return self._run(
            history,
            instructions,
            ModelPlan,
            timeout=50,
            max_retries=0,
            use_tools=False,
        )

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
        return self._run(history, instructions, ModelCheck, timeout=45, max_retries=0)

    def fast_food(self, restaurant: str, history: list[dict]) -> ModelFastFood:
        instructions = (
            f"Suggest 4 realistic orders at {restaurant} for someone trying to eat better. "
            "There is no restaurant dataset. These are estimates. "
            "Skip novelty items and plain lettuce-only orders that nobody would actually buy. "
            "Include a customization tip such as skipping a sauce. "
            "Give a best-effort estimate of the calories and macros for each order and for the tip. "
            "If a published page is found later, those numbers replace the estimate. "
            "Otherwise it stays labeled Estimate. "
            "Reply with JSON: "
            '{"restaurant": "", "note": "one sentence saying these are estimates", '
            '"orders": [{"name": "", "ingredients": "", "why": "two sentences", "serving": "", '
            '"item_type": "meal", "calories": 0, "protein_g": 0, "carbs_g": 0, "fat_g": 0, '
            '"fiber_g": 0, "sugar_g": 0, "sodium_mg": 0, "tip": "skip the sauce", '
            '"tip_ingredients": "", "tip_calories": 0, "tip_protein_g": 0, "tip_carbs_g": 0, '
            '"tip_fat_g": 0, "tip_fiber_g": 0, "tip_sugar_g": 0, "tip_sodium_mg": 0, '
            '"confidence": "medium"}]} . '
            "Do not include a score field. Reply with the JSON object only."
        )
        return self._run(
            history,
            instructions,
            ModelFastFood,
            timeout=40,
            max_retries=0,
            use_tools=False,
        )

    def _run(
        self,
        history,
        instructions: str,
        schema,
        *,
        timeout: float | None = None,
        max_retries: int | None = None,
        use_tools: bool = True,
    ):
        messages = [{"role": "system", "content": _SYSTEM}, {"role": "user", "content": instructions}]
        for message in history[-8:]:
            role = message.get("role")
            content = message.get("content")
            if role in {"user", "assistant"} and content:
                messages.append({"role": role, "content": content})

        limits = {"timeout": timeout, "max_retries": max_retries}
        if not use_tools:
            reply = self.client.complete(messages, tools=None, json_mode=True, **limits)
            return self._parse(messages, reply, schema, **limits)

        for _ in range(4):
            reply = self.client.complete(messages, tools=TOOLS, json_mode=False, **limits)
            if not reply.tool_calls:
                return self._parse(messages, reply, schema, **limits)
            messages.append(assistant_dict(reply))
            for tool_call in reply.tool_calls:
                payload = self.tools.call(tool_call.name, tool_call.arguments)
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": json.dumps(payload),
                    }
                )

        messages.append(
            {
                "role": "user",
                "content": "Stop using tools and reply with the JSON object only.",
            }
        )
        reply = self.client.complete(messages, tools=None, json_mode=True, **limits)
        return self._parse(messages, reply, schema, **limits)

    def _parse(self, messages, reply, schema, **call):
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
            second = self.client.complete(messages, tools=None, json_mode=True, **call)
            try:
                return parse_model(second, schema)
            except (ValueError, ValidationError, json.JSONDecodeError) as exc:
                raise GrokError(
                    "Grok sent a reply I couldn't read. Try rephrasing your request."
                ) from exc


def store_from_history(history: list[dict]) -> str | None:
    text = "\n".join(message.get("content", "") for message in history if message.get("role") == "user")
    return mentioned_store(text)
