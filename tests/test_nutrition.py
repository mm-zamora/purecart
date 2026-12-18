"""Nutrition lookups. HTTP and web search are faked."""

import json

import pytest

from purecart.cart import clean_macros
from purecart.catalog import Catalog, product_from_fields
from purecart.grok_client import GrokError, LLMMessage, ScriptedClient, WebSearchReply
from purecart.knowledge import KnowledgeBase
from purecart.nutrition import OffClient, check_macros, facts_from_off_payload, pick_source_url
from purecart.published import _prompt, published_nutrition
from purecart.retrieval import HashEmbedder, ProductIndex
from purecart.service import Service


def _off_body(calories, protein, carbs, fat, code="111", sodium=0.15):
    return {
        "status": 1,
        "code": code,
        "product": {
            "code": code,
            "product_name": "Peanut butter",
            "brands": "Skippy",
            "ingredients_text": "roasted peanuts, sugar, palm oil, salt",
            "serving_size": "2 tbsp (32 g)",
            "nutriments": {
                "energy-kcal_serving": calories,
                "proteins_serving": protein,
                "carbohydrates_serving": carbs,
                "fat_serving": fat,
                "fiber_serving": 2,
                "sugars_serving": 3,
                "sodium_serving": sodium,
                "sodium_unit": "g",
            },
        },
    }


def test_off_lookup_uses_the_label_and_the_cache(tmp_path):
    calls = []

    def opener(url, timeout):
        calls.append(url)
        return _off_body(190, 7, 6, 16)

    client = OffClient(cache_dir=tmp_path, opener=opener)
    first = client.by_code("111")
    second = client.by_code("111")
    assert first.source_label == "Open Food Facts"
    assert first.calories == 190
    assert first.sodium_mg == pytest.approx(150)
    assert first.source_url.endswith("/product/111")
    assert second.calories == 190
    assert len(calls) == 1


def test_off_lookup_not_found_is_empty(tmp_path):
    client = OffClient(cache_dir=tmp_path, opener=lambda url, timeout: {"status": 0})
    assert client.by_code("missing") is None


def test_off_lookup_timeout_is_empty_and_not_cached(tmp_path):
    calls = []

    def opener(url, timeout):
        calls.append(url)
        raise TimeoutError("timed out")

    client = OffClient(cache_dir=tmp_path, opener=opener)
    assert client.by_code("111") is None
    assert client.by_code("111") is None
    # One retry per call, and a timeout is not cached.
    assert len(calls) == 4


def test_inconsistent_off_payload_is_not_kept():
    payload = _off_body(500, 0, 0, 0)
    assert facts_from_off_payload(payload) is None
    assert check_macros(500, 0, 0, 0) == "inconsistent"


def test_exact_cited_url_beats_the_first_link_on_the_domain():
    cited = [
        "https://www.mcdonalds.com/us/es-us/full-menu.html",
        "https://www.mcdonalds.com/us/en-us/full-menu.html",
    ]
    chosen = pick_source_url(cited, "https://www.mcdonalds.com/us/en-us/full-menu.html?item=bigmac")
    assert chosen == "https://www.mcdonalds.com/us/en-us/full-menu.html"


def test_without_an_exact_match_prefer_www_and_english():
    cited = [
        "https://dev.mcdonalds.com/us/en-us/full-menu.html",
        "https://www.mcdonalds.com/us/es-us/full-menu.html",
        "https://stage.mcdonalds.com/us/en-us/full-menu.html",
        "https://www.mcdonalds.com/us/en-us/full-menu.html",
    ]
    chosen = pick_source_url(cited, "https://www.mcdonalds.com/nutrition")
    assert chosen == "https://www.mcdonalds.com/us/en-us/full-menu.html"


def test_longer_ingredient_name_is_not_double_counted():
    from purecart.fast_food_db import load_fast_food_db, match_ingredients, sum_macros

    chain = load_fast_food_db()["chipotle"]
    matched = match_ingredients("cilantro-lime brown rice", chain)
    names = [item["name"] for item in matched]
    assert "cilantro-lime brown rice" in names
    assert "brown rice" not in names
    facts = sum_macros(matched)
    assert facts is not None
    assert facts.calories == 210


def test_zero_calorie_sum_and_estimate_are_missing():
    from purecart.fast_food_db import sum_macros

    assert sum_macros([{"name": "ice", "calories": 0, "protein_g": 0}]) is None
    assert clean_macros({"calories": 0, "protein_g": 10, "carbs_g": 0, "fat_g": 0}) is None
    kept = clean_macros({"calories": 120, "protein_g": 8, "carbs_g": 10, "fat_g": 4})
    assert kept is not None
    assert kept.calories == 120


def test_chipotle_prompt_asks_for_a_sum_of_the_ingredient_sheet():
    text = _prompt("Chipotle", ["Chicken bowl"])
    assert "US-Nutrition-Facts-Paper-Menu-3-2025.pdf" in text
    assert "standard portions" in text


def test_known_chains_show_orders_without_grok():
    from purecart.fallback_orders import local_fast_food

    chipotle = local_fast_food("Chipotle")
    assert chipotle is not None
    assert chipotle.orders
    bowl = next(order for order in chipotle.orders if order.name == "Chicken bowl")
    assert "ingredient sum" in bowl.macros.source_label
    assert bowl.macros.calories == 180 + 210 + 130 + 20 + 25 + 5
    assert bowl.data_source == "published"

    chick = local_fast_food("chick fil a")
    assert chick is not None and chick.restaurant == "Chick-fil-A"
    big_mac = local_fast_food("Big Mac")
    assert big_mac is not None
    assert big_mac.restaurant == "McDonald's"
    assert any(order.name == "Big Mac" for order in big_mac.orders)
    burger = local_fast_food("Burger King")
    assert burger is not None
    assert burger.orders[0].macros.source_label == "Estimate"
    assert all(order.macros.calories for order in burger.orders)
    for name in ("Taco Bell", "Starbucks", "Panera", "Dunkin'", "Subway", "Wendy's"):
        found = local_fast_food(name)
        assert found is not None and found.restaurant == name
        assert found.orders


def test_published_chipotle_page_is_labeled_and_linked():
    reply = WebSearchReply(
        text=json.dumps(
            {
                "items": [
                    {
                        "name": "Chicken bowl",
                        "found": True,
                        "serving": "1 bowl",
                        "calories": 540,
                        "protein_g": 42,
                        "carbs_g": 52,
                        "fat_g": 14,
                        "fiber_g": 12,
                        "sugar_g": 5,
                        "sodium_mg": 1050,
                        "source_url": "https://www.chipotle.com/nutrition-calculator",
                    }
                ]
            }
        ),
        urls=["https://www.chipotle.com/nutrition-calculator"],
    )
    client = ScriptedClient([], searches=[reply])
    table = published_nutrition(client, "Chipotle", ["Chicken bowl"])
    facts = table["chicken bowl"]
    assert facts.source_label == "Published by Chipotle"
    assert "chipotle.com" in facts.source_url
    assert client.calls[0]["domains"] == ["chipotle.com"]


def test_other_website_is_a_web_source_not_the_chain():
    reply = WebSearchReply(
        text=json.dumps(
            {
                "items": [
                    {
                        "name": "Chicken bowl",
                        "found": True,
                        "calories": 540,
                        "protein_g": 42,
                        "carbs_g": 52,
                        "fat_g": 14,
                        "source_url": "https://www.calorieking.com/chipotle",
                    }
                ]
            }
        ),
        urls=["https://www.calorieking.com/chipotle"],
    )
    table = published_nutrition(ScriptedClient([], searches=[reply]), "Chipotle", ["Chicken bowl"])
    assert table["chicken bowl"].source_label == "Web source"


def test_search_with_nothing_found_does_not_invent_a_source():
    reply = WebSearchReply(
        text=json.dumps({"items": [{"name": "Chicken bowl", "found": False}]}),
        urls=["https://www.chipotle.com/nutrition-calculator"],
    )
    # Restricted search misses, the open search also misses.
    table = published_nutrition(
        ScriptedClient([], searches=[reply, reply]),
        "Chipotle",
        ["Chicken bowl"],
    )
    assert table == {}


def test_search_timeout_raises_a_friendly_error():
    client = ScriptedClient([], searches=[GrokError("Grok took too long to answer. Try again in a moment.")])
    with pytest.raises(GrokError) as caught:
        published_nutrition(client, "Chipotle", ["Chicken bowl"])
    assert "too long" in caught.value.message.lower()
    assert "Traceback" not in caught.value.message


def test_inconsistent_search_numbers_are_an_estimate_without_a_link():
    reply = WebSearchReply(
        text=json.dumps(
            {
                "items": [
                    {
                        "name": "Chicken bowl",
                        "found": True,
                        "calories": 100,
                        "protein_g": 0,
                        "carbs_g": 0,
                        "fat_g": 0,
                        "source_url": "https://www.chipotle.com/nutrition-calculator",
                    }
                ]
            }
        ),
        urls=["https://www.chipotle.com/nutrition-calculator"],
    )
    facts = published_nutrition(ScriptedClient([], searches=[reply]), "Chipotle", ["Chicken bowl"])
    assert facts["chicken bowl"].source_label == "Estimate"
    assert facts["chicken bowl"].source_url == ""


def test_fast_food_page_uses_the_cited_nutrition():
    product = product_from_fields(
        code="1",
        name="Oats",
        brand="Quaker",
        category="oats & oatmeal",
        ingredients="rolled oats",
        nova=1,
        sugars_100g=1,
        added_sugars_100g=0,
    )
    catalog = Catalog([product])
    index = ProductIndex(catalog, embedder=HashEmbedder())
    index.build()
    order = {
        "name": "Chicken bowl",
        "ingredients": "quinoa, avocado, lime crema",
        "why": "A simpler bowl.",
        "serving": "1 bowl",
        "calories": 900,
        "protein_g": 10,
        "carbs_g": 80,
        "fat_g": 40,
        "tip": "Skip the rice",
        "tip_ingredients": "chicken, black beans, salsa",
        "tip_calories": 400,
        "tip_protein_g": 35,
        "tip_carbs_g": 20,
        "tip_fat_g": 10,
    }
    model = LLMMessage(
        content=json.dumps({"restaurant": "Chipotle", "note": "Estimates.", "orders": [order]})
    )
    search = WebSearchReply(
        text=json.dumps(
            {
                "items": [
                    {
                        "name": "Chicken bowl",
                        "found": True,
                        "serving": "1 bowl",
                        "calories": 540,
                        "protein_g": 42,
                        "carbs_g": 52,
                        "fat_g": 14,
                        "sodium_mg": 1000,
                        "source_url": "https://chipotle.com/nutrition",
                    }
                ]
            }
        ),
        urls=["https://chipotle.com/nutrition"],
    )
    service = Service(
        catalog,
        index,
        KnowledgeBase(HashEmbedder()),
        ScriptedClient([model], searches=[search]),
        off=OffClient(cache_dir=index.cache_dir, opener=lambda url, timeout: {"status": 0}),
    )
    result = service.find_fast_food("Chipotle", [{"role": "user", "content": "Chipotle"}])
    card = result.orders[0]
    assert card.macros.calories == 540
    assert card.macros.source_label == "Published by Chipotle"
    assert card.macros.source_url == "https://chipotle.com/nutrition"
    assert card.data_source == "published"
