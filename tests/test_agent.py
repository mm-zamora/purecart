"""The assistant loop, with a scripted Grok client. No network."""

import json

import pytest

from purecart.cart import card_from_product, clean_macros, daily_totals, hydrate_plan, violates_diet
from pathlib import Path

from purecart.catalog import Catalog, product_from_fields
from purecart.nutrition import OffClient
from purecart.grok_client import GrokError, LLMMessage, ScriptedClient, ToolCall, extract_json
from purecart.knowledge import KnowledgeBase
from purecart.retrieval import HashEmbedder, ProductIndex
from purecart.schemas import DayPlan, ModelDay, ModelPlan, ModelUse, ServingUse
from purecart.service import Service


def _oats():
    return product_from_fields(
        code="111",
        name="Rolled Oats",
        brand="Quaker",
        category="oats & oatmeal",
        ingredients="rolled oats",
        nova=1,
        sugars_100g=1,
        added_sugars_100g=0,
    )


def _chicken():
    return product_from_fields(
        code="222",
        name="Chicken breast",
        brand="Store brand",
        category="canned tuna",
        ingredients="chicken breast, water, salt",
        nova=1,
        sugars_100g=0,
        added_sugars_100g=0,
    )


def _service(replies, products):
    catalog = Catalog(products)
    index = ProductIndex(catalog, embedder=HashEmbedder())
    index.build()
    knowledge = KnowledgeBase(HashEmbedder())
    knowledge.build()
    off = OffClient(cache_dir=Path("/tmp/purecart-off-test"), opener=lambda url, timeout: {"status": 0})
    return Service(catalog, index, knowledge, ScriptedClient(replies), off=off), catalog


def test_extract_json_reads_a_fenced_block():
    data = extract_json('Here you go:\n```json\n{"intro": "hi"}\n```')
    assert data == {"intro": "hi"}


def test_grocery_keeps_real_certified_codes_and_drops_invented_ones():
    tool = ToolCall(
        id="call-1",
        name="search_products",
        arguments=json.dumps({"query": "oats", "certified_only": True}),
    )
    payload = {
        "intro": "Oats for the two weeks.",
        "items": [
            {
                "code": "111",
                "quantity": "1 canister",
                "reason": "Plain oats",
                "why": "Just rolled oats, nothing else in the list.",
                "serving": "1/2 cup dry",
                "calories": 150,
                "protein_g": 5,
                "carbs_g": 27,
                "fat_g": 3,
                "fiber_g": 4,
                "sugar_g": 1,
                "sodium_mg": 0,
            },
            {"code": "does-not-exist", "quantity": "1", "reason": "made up"},
        ],
        "combos": [{"name": "Bowl", "codes": ["111", "does-not-exist"], "note": "breakfast"}],
    }
    service, _catalog = _service(
        [LLMMessage(content="", tool_calls=[tool]), LLMMessage(content=json.dumps(payload))],
        [_oats()],
    )
    grocery = service.build_cart(
        [{"role": "user", "content": "high protein breakfast for 2 weeks, I shop at Walmart"}]
    )
    assert [item.id for item in grocery.items] == ["111"]
    assert grocery.items[0].certified
    assert grocery.items[0].score == _oats().score.total
    assert grocery.items[0].macros.calories == 150
    assert grocery.items[0].macros.source == "estimate"
    assert grocery.items[0].data_source == "open_food_facts"
    assert grocery.combos == []  # the combo lost its second real item
    assert grocery.days == 14
    assert "2-week" in grocery.question
    assert service.client.calls[0]["tools"] is True


def test_malformed_json_is_retried_once():
    good = {
        "intro": "Oats.",
        "items": [{"code": "111", "quantity": "1 canister", "reason": "plain"}],
        "combos": [],
    }
    service, _catalog = _service(
        [LLMMessage(content="not json at all"), LLMMessage(content=json.dumps(good))],
        [_oats()],
    )
    grocery = service.build_cart([{"role": "user", "content": "oats please"}])
    assert grocery.items[0].id == "111"
    assert len(service.client.calls) == 2
    assert service.client.calls[1]["json_mode"] is True


def test_a_second_bad_reply_is_a_friendly_error():
    service, _catalog = _service(
        [LLMMessage(content="nope"), LLMMessage(content="still nope")],
        [_oats()],
    )
    with pytest.raises(GrokError) as caught:
        service.build_cart([{"role": "user", "content": "oats"}])
    assert "couldn't read" in caught.value.message.lower()
    assert "Traceback" not in caught.value.message


def test_vegetarian_request_drops_meat():
    chicken = _chicken()
    assert chicken.is_meat
    assert violates_diet(chicken, "make it vegetarian")
    assert not violates_diet(_oats(), "make it vegetarian")
    tool = ToolCall(id="c", name="search_products", arguments='{"query": "protein", "certified_only": true}')
    payload = {
        "intro": "Protein.",
        "items": [
            {"code": "222", "quantity": "4", "reason": "chicken"},
            {"code": "111", "quantity": "1", "reason": "oats"},
        ],
        "combos": [],
    }
    service, _catalog = _service(
        [LLMMessage(tool_calls=[tool]), LLMMessage(content=json.dumps(payload))],
        [_oats(), chicken],
    )
    grocery = service.build_cart([{"role": "user", "content": "groceries, make it vegetarian"}])
    assert [item.id for item in grocery.items] == ["111"]


def test_daily_totals_add_up_servings():
    card = card_from_product(
        _oats(),
        macros=clean_macros(
            {"calories": 150, "protein_g": 5, "carbs_g": 27, "fat_g": 3, "sugar_g": 1},
            "1/2 cup",
        ),
    )
    day = DayPlan(
        day=1,
        title="Day 1",
        breakfast=[ServingUse(id="111", servings=2)],
        lunch=[ServingUse(id="111", servings=1)],
        dinner=[],
        snacks=[],
    )
    totals = daily_totals(day, {"111": card})
    assert totals.calories == 450
    assert totals.protein_g == 15
    assert totals.carbs_g == 81
    assert totals.fat_g == 9
    assert totals.estimated is True


def test_one_week_is_repeated_to_fill_two_weeks():
    card = card_from_product(
        _oats(),
        macros=clean_macros({"calories": 150, "protein_g": 5, "carbs_g": 27, "fat_g": 3}),
    )
    model = ModelPlan(
        days=[
            ModelDay(day=n, title=f"Day {n}", breakfast=[ModelUse(code="111", servings=1)])
            for n in range(1, 8)
        ]
    )
    plan = hydrate_plan(model, [card], days=14)
    assert len(plan.days) == 14
    assert plan.days[7].title == "Day 8"
    assert plan.days[7].breakfast[0].id == "111"
    assert daily_totals(plan.days[0], {"111": card}).calories == daily_totals(
        plan.days[7], {"111": card}
    ).calories


def test_plan_servings_are_clamped_and_unknown_codes_drop():
    card = card_from_product(_oats())
    model = ModelPlan(
        days=[
            ModelDay(
                day=1,
                title="Day 1",
                breakfast=[ModelUse(code="111", servings=9), ModelUse(code="missing", servings=1)],
            )
        ]
    )
    plan = hydrate_plan(model, [card])
    assert len(plan.days[0].breakfast) == 1
    assert plan.days[0].breakfast[0].servings == 3


def test_fast_food_orders_are_ranked_by_the_python_score():
    worse = {
        "name": "Large burger",
        "ingredients": "beef, bun, high fructose corn syrup, yellow 5, cheese",
        "why": "This is the heavier option.",
        "serving": "1 burger",
        "calories": 700,
        "protein_g": 30,
        "carbs_g": 50,
        "fat_g": 38,
        "sugar_g": 12,
        "sodium_mg": 1200,
        "tip": "Skip the sauce",
        "tip_ingredients": "beef, bun, cheese",
        "tip_calories": 550,
        "tip_protein_g": 28,
        "tip_carbs_g": 40,
        "tip_fat_g": 28,
        "tip_sugar_g": 6,
        "tip_sodium_mg": 900,
    }
    better = {
        "name": "Grilled chicken plate",
        "ingredients": "grilled chicken, rice, black beans, tomato, lettuce, salsa",
        "why": "A simpler plate.",
        "serving": "1 bowl",
        "calories": 520,
        "protein_g": 40,
        "carbs_g": 48,
        "fat_g": 12,
        "fiber_g": 10,
        "sugar_g": 4,
        "sodium_mg": 700,
        "tip": "",
        "tip_ingredients": "",
    }
    payload = {"restaurant": "Chipotle", "note": "Estimates.", "orders": [worse, better]}
    service, _catalog = _service([LLMMessage(content=json.dumps(payload))], [_oats()])
    result = service.find_fast_food("Chipotle", [{"role": "user", "content": "Chipotle"}])
    assert result.orders[0].name == "Grilled chicken plate"
    assert result.orders[0].score >= result.orders[1].score
    assert result.orders[0].data_source == "estimate"
    assert result.orders[0].macros.source_label == "Estimate"
    assert not result.orders[0].macros.source_url
    assert result.orders[1].certified is False
    assert result.orders[1].tip_score is not None
    assert "Estimated change" in result.orders[1].tip_delta
