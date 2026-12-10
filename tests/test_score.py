"""The score is computed in Python. These tests never call the API."""

import pytest

from purecart.config import FAST_FOOD_WEIGHTS, GROCERY_WEIGHTS
from purecart.scoring import Nutrition, score_color, score_product


def test_weights_cover_the_whole_score():
    assert sum(GROCERY_WEIGHTS.values()) == pytest.approx(1)
    assert sum(FAST_FOOD_WEIGHTS.values()) == pytest.approx(1)


def test_plain_produce_is_certified_and_the_math_is_stable():
    result = score_product(
        "spinach",
        nova_group=1,
        sugars_100g=0,
        added_sugars_100g=0,
        item_type="produce",
        category="frozen vegetables",
        name="Spinach",
    )
    assert result.ingredients == 100
    assert result.sugar == 100
    assert result.processing == 100
    assert result.macros == 96
    # 0.4*100 + 0.2*100 + 0.2*100 + 0.2*96 = 99.2
    assert result.total == 99
    assert result.certified
    assert result.color == "green"
    assert result.confidence == "high"


def test_blank_ingredient_list_is_not_certified():
    result = score_product("", nova_group=1, item_type="produce", name="Mystery")
    assert result.total == 0
    assert result.certified is False
    assert result.confidence == "low"


def test_score_stays_inside_0_to_100():
    samples = [
        "water",
        "sugar, sugar, sugar, corn syrup, maltodextrin",
        ", ".join(f"ingredient {i}" for i in range(30)),
        "",
    ]
    for text in samples:
        result = score_product(text, nova_group=4, sugars_100g=40, added_sugars_100g=40)
        assert 0 <= result.total <= 100
        assert result.color == score_color(result.total)


def test_color_bands():
    assert score_color(80) == "green"
    assert score_color(100) == "green"
    assert score_color(79) == "yellow"
    assert score_color(50) == "yellow"
    assert score_color(49) == "red"


def test_added_sugar_lowers_the_sugar_component():
    plain = score_product(
        "rolled oats",
        nova_group=1,
        sugars_100g=1,
        added_sugars_100g=0,
        item_type="grain",
        name="Rolled oats",
    )
    sweet = score_product(
        "rolled oats, cane sugar",
        nova_group=3,
        sugars_100g=18,
        added_sugars_100g=16,
        item_type="grain",
        name="Sweetened oats",
    )
    assert plain.sugar == 100
    assert sweet.sugar < 40
    assert sweet.total < plain.total


def test_zero_added_sugar_field_loses_to_the_ingredient_list():
    # Some rows say 0 g added sugar while the list clearly contains syrup.
    result = score_product(
        "water, fructose - glucose syrup, carbon dioxide, caramel color",
        nova_group=4,
        sugars_100g=10.6,
        added_sugars_100g=0,
        item_type="drink",
        name="Cola",
    )
    assert result.sugar < 20
    assert "list" in result.sugar_basis.lower()
    assert "high fructose corn syrup" in result.disqualifiers


def test_sugar_snap_peas_are_not_added_sugar():
    result = score_product(
        "sugar snap peas",
        nova_group=1,
        sugars_100g=4,
        added_sugars_100g=0,
        item_type="produce",
        name="Sugar snap peas",
    )
    assert result.report.of_kind("refined") == []
    assert result.sugar == 100
    assert result.certified


def test_no_sugar_added_phrase_is_not_a_hit():
    result = score_product(
        "apples, ascorbic acid, no sugar added",
        nova_group=1,
        sugars_100g=10,
        added_sugars_100g=0,
        item_type="produce",
        name="Applesauce",
    )
    assert result.report.of_kind("refined") == []


def test_serving_macros_change_the_macro_piece():
    lean = Nutrition(
        calories=180,
        protein_g=32,
        carbs_g=0,
        fat_g=4,
        sugar_g=0,
        sodium_mg=280,
        source="ai_estimate",
    )
    sugary = Nutrition(
        calories=180,
        protein_g=2,
        carbs_g=28,
        fat_g=4,
        sugar_g=24,
        sodium_mg=280,
        source="ai_estimate",
    )
    base = dict(nova_group=1, item_type="protein", name="Tuna")
    high = score_product("tuna, water, salt", nutrition=lean, **base)
    low = score_product("tuna, water, sugar", nutrition=sugary, sugars_100g=12, added_sugars_100g=10, **base)
    assert high.macros > low.macros
    assert "estimated" in high.macro_basis.lower()


def test_fast_food_rubric_is_lenient_on_processing_but_not_on_hfcs():
    ingredients = "chicken breast, brown rice, black beans, tomato, onion, salt, olive oil"
    nutrition = Nutrition(
        calories=540,
        protein_g=40,
        carbs_g=48,
        fat_g=14,
        fiber_g=11,
        sugar_g=4,
        sodium_mg=760,
        source="ai_estimate",
    )
    grocery = score_product(
        ingredients,
        nova_group=4,
        nutrition=nutrition,
        item_type="meal",
        rubric="grocery",
        name="Chicken bowl",
    )
    fast = score_product(
        ingredients,
        nutrition=nutrition,
        item_type="meal",
        rubric="fast_food",
        name="Chicken bowl",
    )
    assert fast.total >= grocery.total
    assert fast.confidence == "medium"

    burger = score_product(
        "beef patty, bun (enriched flour, high fructose corn syrup, yellow 5), "
        "cheese, sauce (soybean oil, high fructose corn syrup), pickles",
        nutrition=Nutrition(
            calories=560,
            protein_g=25,
            carbs_g=46,
            fat_g=30,
            sugar_g=9,
            sodium_mg=1050,
            source="ai_estimate",
        ),
        item_type="meal",
        rubric="fast_food",
        name="Burger",
    )
    assert burger.certified is False
    assert burger.total < 70
    assert "high fructose corn syrup" in burger.disqualifiers
    assert "Yellow 5" in burger.disqualifiers


def test_unreliable_list_cannot_be_certified():
    result = score_product(
        "spinach",
        nova_group=1,
        sugars_100g=0,
        added_sugars_100g=0,
        item_type="produce",
        name="Spinach",
        reliable=False,
    )
    assert result.total >= 80
    assert result.certified is False
    assert result.confidence == "low"


def test_coconut_sugar_is_not_counted_as_plain_sugar():
    result = score_product(
        "oats, coconut sugar",
        nova_group=3,
        added_sugars_100g=0,
        item_type="grain",
        name="Oats",
    )
    kinds = {flag.kind for flag in result.report.flags}
    assert "less_refined" in kinds
    assert "refined" not in kinds
