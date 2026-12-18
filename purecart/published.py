"""Ask Grok to look up a chain's published nutrition, then keep the citations.

The call uses the Responses API with a server-side web_search tool, so it
needs the same XAI_API_KEY as the rest of the app and no second key.
Numbers are only treated as sourced when a cited URL survives the sanity check.
"""

from purecart.grok_client import GrokError, extract_json
from purecart.nutrition import NutritionFacts, chain_match, label_external_facts


def _prompt(restaurant: str, names: list[str]) -> str:
    listed = "\n".join(f"- {name}" for name in names)
    return (
        f"Look up published nutrition for these items at {restaurant}. "
        "Use web search and prefer the restaurant's own nutrition page. "
        "Some chains, including Chipotle, publish nutrition per ingredient rather than per order. "
        "When that is the case, add the standard portions that make up the order and cite that page. "
        "Chipotle's US sheet is "
        "https://www.chipotle.com/content/dam/chipotle/menu/nutrition/US-Nutrition-Facts-Paper-Menu-3-2025.pdf. "
        "Reply with JSON only, no markdown:\n"
        '{"items": [{"name": "", "found": true, "serving": "", "calories": 0, '
        '"protein_g": 0, "carbs_g": 0, "fat_g": 0, "fiber_g": 0, "sugar_g": 0, '
        '"sodium_mg": 0, "source_url": ""}]}\n'
        "Set found to true when the number is printed or is the sum of printed ingredient portions. "
        "Set found to false when the page does not support the number. Do not invent a figure. "
        "Put the page you used in source_url. sodium_mg is milligrams. Calories are kilocalories.\n"
        f"Items:\n{listed}"
    )


def _key(name: str) -> str:
    return " ".join((name or "").lower().split())


def published_nutrition(client, restaurant: str, names: list[str]) -> dict[str, NutritionFacts]:
    """Map a menu-item name to facts. Missing items are simply absent."""
    names = [name for name in names if name]
    if not names:
        return {}
    matched = chain_match(restaurant)
    domains = matched[1] if matched else None
    first = client.web_search(_prompt(restaurant, names), allowed_domains=domains)
    found = _read(first, restaurant)
    if found or not domains:
        return found
    try:
        second = client.web_search(_prompt(restaurant, names), allowed_domains=None)
    except GrokError:
        return found
    return _read(second, restaurant) or found


def _read(reply, restaurant: str) -> dict[str, NutritionFacts]:
    try:
        data = extract_json(reply.text or "")
    except (ValueError, TypeError):
        return {}
    rows = data.get("items") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        return {}
    found = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        facts = label_external_facts(row, list(reply.urls or []), restaurant)
        name = _key(str(row.get("name") or ""))
        if facts is not None and name:
            found[name] = facts
    return found


def match_item(table: dict[str, NutritionFacts], name: str) -> NutritionFacts | None:
    key = _key(name)
    if key in table:
        return table[key]
    for label, facts in table.items():
        if key and (key in label or label in key):
            return facts
    return None
