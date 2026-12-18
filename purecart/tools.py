"""Tools the assistant can call. Each one runs locally and returns plain JSON."""

import json

from purecart.my_cart import (
    add_product,
    cart_snapshot,
    clear_cart,
    remove_match,
    summarize,
)
from purecart.scoring import Nutrition, score_product

_CART_TOOL_NAMES = {"add_to_cart", "remove_from_cart", "view_cart", "clear_cart"}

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
    {
        "type": "function",
        "function": {
            "name": "view_cart",
            "description": "List the items the shopper has saved in My Cart.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "add_to_cart",
            "description": (
                "Add a real packaged product to My Cart. Pass a barcode from "
                "search_products when you have one, or a product name to search. "
                "Adding a product that is already saved increases its quantity."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Product name, such as Greek yogurt or Skippy.",
                    },
                    "code": {
                        "type": "string",
                        "description": "Barcode returned by search_products.",
                    },
                    "quantity": {"type": "integer"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "remove_from_cart",
            "description": "Remove one saved My Cart item by name, brand, or barcode.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "code": {"type": "string"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "clear_cart",
            "description": "Remove every item from My Cart.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
]


def tools_for(include_cart: bool) -> list:
    if include_cart:
        return TOOLS
    return [tool for tool in TOOLS if tool["function"]["name"] not in _CART_TOOL_NAMES]


class ToolKit:
    def __init__(self, index, knowledge, cart=None):
        self.index = index
        self.knowledge = knowledge
        self.cart = cart
        self.cart_tools = False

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
            if name in _CART_TOOL_NAMES:
                return self._cart_tool(name, args)
        except Exception:
            return {"error": f"{name} failed"}
        return {"error": f"unknown tool {name}"}

    def _cart_tool(self, name: str, args: dict) -> dict:
        if not self.cart_tools or self.cart is None:
            return {"error": "My Cart tools are not available for this request."}
        if name == "view_cart":
            return {"items": cart_snapshot(self.cart), "summary": summarize(self.cart)}
        if name == "clear_cart":
            removed = len(self.cart.lines)
            clear_cart(self.cart)
            return {"cleared": True, "removed": removed}
        if name == "add_to_cart":
            return self._add_to_cart(args)
        if name == "remove_from_cart":
            return self._remove_from_cart(args)
        return {"error": f"unknown tool {name}"}

    def _add_to_cart(self, args: dict) -> dict:
        code = str(args.get("code") or "").strip()
        query = str(args.get("query") or args.get("name") or "").strip()
        quantity = _int(args.get("quantity"), default=1)
        quantity = max(1, min(quantity, 24))
        product = self.index.catalog.get(code) if code else None
        if product is None and query:
            hits = self.index.search(query, limit=4)
            product = hits[0] if hits else None
        if product is None:
            return {"error": "No packaged product matched that.", "query": query or code}
        already = any(
            line.barcode == product.code or line.name.lower() == product.name.lower()
            for line in self.cart.lines
        )
        line = add_product(self.cart, product, quantity=quantity)
        return {
            "name": line.name,
            "brand": line.brand,
            "barcode": line.barcode,
            "quantity": line.quantity,
            "added": quantity,
            "score": line.score,
            "certified": line.certified,
            "already_there": already,
        }

    def _remove_from_cart(self, args: dict) -> dict:
        query = str(args.get("query") or args.get("name") or args.get("code") or "").strip()
        if not query:
            return {"error": "Say which item to remove."}
        removed = remove_match(self.cart, query)
        if removed is None:
            return {
                "error": "That item is not in My Cart.",
                "items": cart_snapshot(self.cart),
            }
        return {
            "removed": removed.name,
            "brand": removed.brand,
            "barcode": removed.barcode,
            "items": cart_snapshot(self.cart),
        }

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


def _int(value, default: int = 1) -> int:
    if value is None or value == "":
        return default
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _float(value):
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
