"""Tools the assistant can call. Each one runs locally and returns plain JSON."""

import json

from purecart.scoring import Nutrition, score_product

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "search_products",
            "description": (
                "Search the Open Food Facts grocery index. Returns real products "
                "with ingredients, sugars, NOVA, and the PureCart score. Call this "
                "before recommending a packaged food."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "limit": {"type": "integer"},
                    "certified_only": {"type": "boolean"},
                    "store": {
                        "type": "string",
                        "description": "Store the shopper named, such as Walmart or Target.",
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "score_ingredients",
            "description": (
                "Score one ingredient list with the PureCart rules. Use this for "
                "a restaurant order or any product that search_products did not return. "
                "Do not invent your own score."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "ingredients": {"type": "string"},
                    "item_type": {"type": "string"},
                    "name": {"type": "string"},
                    "nova_group": {"type": "integer"},
                    "sugars_100g": {"type": "number"},
                    "added_sugars_100g": {"type": "number"},
                    "rubric": {"type": "string", "enum": ["grocery", "fast_food"]},
                    "calories": {"type": "number"},
                    "protein_g": {"type": "number"},
                    "carbs_g": {"type": "number"},
                    "fat_g": {"type": "number"},
                    "fiber_g": {"type": "number"},
                    "sugar_g": {"type": "number"},
                    "sodium_mg": {"type": "number"},
                },
                "required": ["ingredients"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_additive_info",
            "description": "Look up short notes on flagged additives and on how the score works.",
            "parameters": {
                "type": "object",
                "properties": {
                    "names": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["names"],
            },
        },
    },
]


class ToolKit:
    def __init__(self, index, knowledge):
        self.index = index
        self.knowledge = knowledge

    def call(self, name: str, arguments) -> dict:
        try:
            if isinstance(arguments, str):
                args = json.loads(arguments or "{}")
            elif isinstance(arguments, dict):
                args = arguments
            else:
                return {"error": "arguments were not valid JSON"}
        except json.JSONDecodeError:
            return {"error": "arguments were not valid JSON"}
        if not isinstance(args, dict):
            return {"error": "arguments were not an object"}
        try:
            if name == "search_products":
                return {
                    "results": self.index.search_public(
                        query=str(args.get("query") or ""),
                        limit=args.get("limit") or 6,
                        certified_only=bool(args.get("certified_only")),
                        store=args.get("store"),
                    )
                }
            if name == "score_ingredients":
                return {"score": self._score(args)}
            if name == "get_additive_info":
                names = args.get("names") or []
                if isinstance(names, str):
                    names = [names]
                return {"notes": self.knowledge.lookup(names, k=3)}
        except Exception:
            return {"error": f"{name} failed"}
        return {"error": f"unknown tool {name}"}

    def _score(self, args: dict) -> dict:
        nutrition = None
        if args.get("calories") is not None:
            nutrition = Nutrition(
                calories=_float(args.get("calories")),
                protein_g=_float(args.get("protein_g")),
                carbs_g=_float(args.get("carbs_g")),
                fat_g=_float(args.get("fat_g")),
                fiber_g=_float(args.get("fiber_g")),
                sugar_g=_float(args.get("sugar_g")),
                sodium_mg=_float(args.get("sodium_mg")),
                source="ai_estimate",
            )
        rubric = args.get("rubric") or "grocery"
        if rubric not in {"grocery", "fast_food"}:
            rubric = "grocery"
        nova = args.get("nova_group")
        try:
            nova = int(nova) if nova is not None else None
        except (TypeError, ValueError):
            nova = None
        result = score_product(
            str(args.get("ingredients") or ""),
            nova_group=nova,
            sugars_100g=_float(args.get("sugars_100g")),
            added_sugars_100g=_float(args.get("added_sugars_100g")),
            nutrition=nutrition,
            item_type=str(args.get("item_type") or "packaged"),
            name=str(args.get("name") or ""),
            rubric=rubric,
        )
        return result.as_dict()


def _float(value):
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
