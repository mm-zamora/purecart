"""One live Grok call per page. Requires XAI_API_KEY. Never prints the key.

    python scripts/smoke_test.py

Product Check looks up Skippy in Open Food Facts (the extract, then the API
if that row has no nutrition yet) and asks Grok only for the short note.
Big Mac and Chipotle use the Responses API web_search tool on grok-4.7
(or XAI_MODEL). Smart Cart builds a list and then a meal plan.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from purecart.catalog import get_catalog  # noqa: E402
from purecart.config import DEFAULT_MODEL  # noqa: E402
from purecart.grok_client import MissingKeyError, build_client, get_model  # noqa: E402
from purecart.knowledge import KnowledgeBase  # noqa: E402
from purecart.retrieval import ProductIndex  # noqa: E402
from purecart.service import Service  # noqa: E402


def main() -> int:
    model = get_model()
    print(f"model: {model or DEFAULT_MODEL}")
    print("search: Responses API tool type web_search (filters.allowed_domains for a known chain)")
    client = build_client()
    if client is None:
        print("FAIL  no XAI_API_KEY set")
        return 1

    catalog = get_catalog()
    index = ProductIndex(catalog)
    index.build()
    knowledge = KnowledgeBase(index.embedder)
    knowledge.build()
    service = Service(catalog, index, knowledge, client)
    checks = [
        ("product check Skippy", _skippy, service),
        ("product check Big Mac", _big_mac, service),
        ("fast food Chipotle", _chipotle, service),
        ("smart cart and meal plan", _cart, service),
    ]
    failed = 0
    for name, fn, svc in checks:
        try:
            ok, detail = fn(svc)
        except MissingKeyError:
            ok, detail = False, "no API key"
        except Exception as exc:
            ok, detail = False, exc.__class__.__name__
        print(("PASS  " if ok else "FAIL  ") + name + (f" — {detail}" if detail else ""))
        failed += not ok
    print(f"{len(checks) - failed} passed, {failed} failed")
    return 1 if failed else 0


def _skippy(service: Service):
    result = service.check_product("Skippy natural peanut butter", [{"role": "user", "content": "Skippy natural peanut butter"}])
    card = result.card
    if card is None:
        return False, result.message or result.kind
    sourced = card.macros.source == "open_food_facts" and card.macros.calories is not None
    return sourced, f"score {card.score}, {card.macros.source_label}, {card.macros.calories} kcal"


def _big_mac(service: Service):
    result = service.check_product("McDonald's Big Mac", [{"role": "user", "content": "McDonald's Big Mac"}])
    card = result.card
    if card is None:
        return False, result.message or result.kind
    return _sourced_or_estimate(card), f"score {card.score}, {card.macros.source_label}"


def _chipotle(service: Service):
    result = service.find_fast_food("Chipotle", [{"role": "user", "content": "Chipotle"}])
    if not result.orders:
        return False, result.note
    bad = [
        order.name
        for order in result.orders
        if order.macros.source in {"published", "web"} and not order.macros.source_url
    ]
    if bad:
        return False, "sourced order missing a URL: " + ", ".join(bad)
    labels = ", ".join(f"{order.name} ({order.macros.source_label})" for order in result.orders[:3])
    return True, labels


def _cart(service: Service):
    history = [{"role": "user", "content": "low fat high protein groceries for 2 weeks at Walmart"}]
    grocery = service.build_cart(history)
    if len(grocery.items) < 4:
        return False, f"only {len(grocery.items)} items"
    history.append({"role": "assistant", "content": grocery.intro})
    history.append({"role": "user", "content": "yes"})
    plan = service.build_plan(grocery, history)
    if not plan.days:
        return False, "no meal plan days"
    unsourced = [
        item.name
        for item in grocery.items
        if item.macros.source == "open_food_facts" and not item.macros.source_url
    ]
    if unsourced:
        return False, "Open Food Facts row without a URL"
    off = sum(item.macros.source == "open_food_facts" for item in grocery.items)
    return True, f"{len(grocery.items)} items, {off} from Open Food Facts, {len(plan.days)} days"


def _sourced_or_estimate(card) -> bool:
    if card.macros.source in {"published", "web"}:
        return bool(card.macros.source_url)
    if card.macros.source == "estimate":
        return not card.macros.source_url
    if card.macros.source == "open_food_facts":
        return bool(card.macros.source_url)
    return False


if __name__ == "__main__":
    sys.exit(main())
