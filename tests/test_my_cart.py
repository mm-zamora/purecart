"""Saved My Cart state, aisle export, and the agent's cart tools. No network."""

import csv
import io
import json
from pathlib import Path

from purecart.cart import daily_totals
from purecart.catalog import Catalog, product_from_fields
from purecart.grok_client import LLMMessage, ScriptedClient, ToolCall
from purecart.knowledge import KnowledgeBase
from purecart.my_cart import (
    ShoppingCart,
    add_card,
    add_ingredient,
    add_product,
    change_quantity,
    clear_cart,
    export_csv,
    export_text,
    hydrate_recipes,
    line_to_card,
    looks_like_cart_command,
    remove_line,
    remove_match,
    replace_with_product,
    summarize,
    totals_for_uses,
)
from purecart.nutrition import NutritionFacts, OffClient
from purecart.retrieval import HashEmbedder, ProductIndex
from purecart.schemas import (
    Card,
    DayPlan,
    ModelRecipe,
    ModelRecipeUse,
    ModelRecipes,
    ServingUse,
)
from purecart.service import Service
from purecart.tools import ToolKit, tools_for


def _facts(**kwargs):
    values = {
        "serving": "1 serving",
        "calories": 150,
        "protein_g": 5,
        "carbs_g": 27,
        "fat_g": 3,
        "fiber_g": 4,
        "sugar_g": 1,
        "sodium_mg": 0,
        "source": "open_food_facts",
        "source_label": "Open Food Facts",
    }
    values.update(kwargs)
    return NutritionFacts(**values)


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
        facts=_facts(),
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


def _yogurt():
    return product_from_fields(
        code="333",
        name="Greek yogurt",
        brand="Fage",
        category="yogurt",
        ingredients="milk, live cultures",
        nova=1,
        sugars_100g=4,
        added_sugars_100g=0,
    )


def _skippy():
    return product_from_fields(
        code="444",
        name="Creamy peanut butter",
        brand="Skippy",
        category="peanut butter",
        ingredients="roasted peanuts, sugar, hydrogenated vegetable oil, salt",
        nova=4,
        sugars_100g=9,
        added_sugars_100g=6,
    )


def _diet_cola():
    return product_from_fields(
        code="501",
        name="Diet cola",
        brand="Big Soda",
        category="soda",
        ingredients="carbonated water, caramel color, aspartame, phosphoric acid",
        nova=4,
        sugars_100g=0,
        added_sugars_100g=0,
    )


def _sparkling_cola():
    return product_from_fields(
        code="502",
        name="Sparkling cola",
        brand="Clear Co",
        category="soda",
        ingredients="carbonated water, lemon juice",
        nova=1,
        sugars_100g=0,
        added_sugars_100g=0,
    )


def test_add_dedupes_by_barcode_or_normalized_name_and_increments():
    cart = ShoppingCart()
    first = add_product(cart, _oats())
    second = add_product(cart, _oats())
    assert first is second
    assert len(cart.lines) == 1
    assert cart.lines[0].quantity == 2
    assert cart.lines[0].barcode == "111"
    assert cart.lines[0].certified

    card = Card(
        id="111",
        name="rolled   oats",
        brand="Quaker",
        score=90,
        certified=True,
        color="green",
        group="grains and carbs",
    )
    add_card(cart, card)
    assert len(cart.lines) == 1
    assert cart.lines[0].quantity == 3

    add_product(cart, _chicken())
    assert len(cart.lines) == 2
    assert [line.barcode for line in cart.lines] == ["111", "222"]


def test_individual_ingredients_are_their_own_lines():
    cart = ShoppingCart()
    added = add_ingredient(cart, "rolled oats", parent="Granola")
    again = add_ingredient(cart, "Rolled Oats", parent="Granola")
    assert added is again
    assert added.kind == "ingredient"
    assert added.quantity == 2
    assert added.parent == "Granola"
    assert added.score is not None
    salt = add_ingredient(cart, "sea salt", parent="Granola")
    assert salt is not None
    assert len(cart.lines) == 2
    assert salt.kind == "ingredient"
    assert salt.name == "sea salt"
    assert add_ingredient(cart, "  ") is None


def test_remove_quantity_and_clear():
    cart = ShoppingCart()
    oats = add_product(cart, _oats(), quantity=2)
    add_product(cart, _skippy())
    change_quantity(cart, oats.key, -1)
    assert oats.quantity == 1
    change_quantity(cart, oats.key, -1)
    assert all(line.barcode != "111" for line in cart.lines)
    removed = remove_match(cart, "Skippy")
    assert removed is not None
    assert removed.brand == "Skippy"
    assert cart.lines == []

    add_product(cart, _oats())
    add_product(cart, _yogurt())
    clear_cart(cart)
    assert cart.lines == []
    assert remove_line(cart, "missing") is None


def test_summary_counts_items_certified_and_average_score():
    cart = ShoppingCart()
    add_product(cart, _oats(), quantity=1)
    line = cart.lines[0]
    line.score = 80
    line.certified = True
    other = add_product(cart, _chicken(), quantity=3)
    other.score = 100
    other.certified = False
    stats = summarize(cart)
    assert stats["total_items"] == 4
    assert stats["certified_count"] == 1
    assert stats["average_score"] == round((80 + 300) / 4)


def test_aisle_export_groups_txt_and_csv():
    cart = ShoppingCart()
    add_product(cart, _yogurt())
    add_product(cart, _oats(), quantity=2)
    add_product(cart, _chicken())
    text = export_text(cart)
    assert text.index("Proteins") < text.index("Grains and carbs")
    assert text.index("Grains and carbs") < text.index("Dairy or alternatives")
    assert "Rolled Oats (Quaker) × 2" in text
    assert "Greek yogurt" in text
    assert "Not medical advice." in text

    rows = list(csv.DictReader(io.StringIO(export_csv(cart))))
    assert [row["aisle"] for row in rows] == [
        "proteins",
        "grains and carbs",
        "dairy or alternatives",
    ]
    oats = rows[1]
    assert oats["product"] == "Rolled Oats"
    assert oats["quantity"] == "2"
    assert oats["barcode"] == "111"

    clear_cart(cart)
    assert "Nothing saved yet." in export_text(cart)
    assert export_csv(cart).splitlines() == [
        "aisle,product,brand,quantity,score,certified,barcode,kind"
    ]


def test_swap_keeps_quantity():
    cart = ShoppingCart()
    old = add_product(cart, _skippy(), quantity=2)
    replaced = replace_with_product(cart, old.key, _oats())
    assert replaced is not None
    assert len(cart.lines) == 1
    assert replaced.name == "Rolled Oats"
    assert replaced.quantity == 2
    assert replaced.barcode == "111"


def test_recipe_and_plan_totals_are_added_in_python():
    cart = ShoppingCart()
    oats = add_product(cart, _oats(), quantity=4)
    salt = add_ingredient(cart, "sea salt")
    assert salt is not None
    cards = [line_to_card(oats), line_to_card(salt)]
    by_id = {card.id: card for card in cards}
    totals = totals_for_uses([(oats.barcode, 2), (salt.key, 1)], by_id)
    assert totals.calories == 300
    assert totals.protein_g == 10
    assert totals.carbs_g == 54
    assert totals.fat_g == 6
    assert salt.name in totals.skipped
    assert "Added up in the app." in totals.caption

    day = DayPlan(
        day=1,
        title="Day 1",
        breakfast=[ServingUse(id=oats.barcode, servings=2)],
        lunch=[],
        dinner=[],
        snacks=[ServingUse(id=salt.key, servings=1)],
    )
    plan_totals = daily_totals(day, by_id)
    assert plan_totals.calories == 300
    assert salt.name in plan_totals.skipped

    model = ModelRecipes(
        intro="Two bowls.",
        recipes=[
            ModelRecipe(
                title="Oat bowl",
                servings=1,
                steps=["Stir."],
                uses=[
                    ModelRecipeUse(code="111", servings=2),
                    ModelRecipeUse(code="does-not-exist", servings=1),
                ],
            ),
            ModelRecipe(title="Empty", uses=[ModelRecipeUse(code="missing", servings=1)]),
        ],
    )
    intro, recipes = hydrate_recipes(model, cards)
    assert intro == "Two bowls."
    assert len(recipes) == 1
    assert recipes[0].title == "Oat bowl"
    assert recipes[0].totals.calories == 300
    assert [use.name for use in recipes[0].uses] == ["Rolled Oats"]


def test_cart_commands_are_not_ordinary_grocery_requests():
    assert looks_like_cart_command("add Greek yogurt to my cart")
    assert looks_like_cart_command("remove Skippy from my cart")
    assert looks_like_cart_command("what's in my cart")
    assert not looks_like_cart_command("low sugar groceries for 2 weeks. I shop at Walmart.")
    assert not looks_like_cart_command("build a cart of high protein snacks")


def _index(products):
    catalog = Catalog(products)
    index = ProductIndex(catalog, embedder=HashEmbedder())
    index.build()
    knowledge = KnowledgeBase(HashEmbedder())
    knowledge.build()
    return catalog, index, knowledge


def test_cart_tools_add_increment_and_remove_without_a_model():
    products = [_oats(), _skippy()]
    _catalog, index, knowledge = _index(products)
    cart = ShoppingCart()
    tools = ToolKit(index, knowledge, cart=cart)
    blocked = tools.call("add_to_cart", {"query": "Rolled Oats"})
    assert "not available" in blocked["error"]
    assert cart.lines == []

    tools.cart_tools = True
    added = tools.call("add_to_cart", {"code": "111"})
    again = tools.call("add_to_cart", {"query": "rolled oats"})
    assert added["name"] == "Rolled Oats"
    assert again["quantity"] == 2
    assert again["already_there"] is True
    assert len(cart.lines) == 1

    tools.call("add_to_cart", {"query": "Skippy"})
    removed = tools.call("remove_from_cart", {"query": "Skippy"})
    assert removed["removed"] == "Creamy peanut butter"
    assert [line.barcode for line in cart.lines] == ["111"]
    assert "add_to_cart" not in {tool["function"]["name"] for tool in tools_for(False)}
    assert "add_to_cart" in {tool["function"]["name"] for tool in tools_for(True)}


def test_agent_add_and_remove_follow_the_tool_calls():
    products = [_oats(), _skippy()]
    catalog, index, knowledge = _index(products)
    cart = ShoppingCart()
    add_call = ToolCall(
        id="add-1",
        name="add_to_cart",
        arguments=json.dumps({"query": "Rolled Oats", "quantity": 1}),
    )
    remove_call = ToolCall(
        id="rm-1",
        name="remove_from_cart",
        arguments=json.dumps({"query": "Skippy"}),
    )
    client = ScriptedClient(
        [
            LLMMessage(content="", tool_calls=[add_call]),
            LLMMessage(content=json.dumps({"reply": "Added Rolled Oats to your cart."})),
            LLMMessage(content="", tool_calls=[remove_call]),
            LLMMessage(content=json.dumps({"reply": "Removed Skippy from your cart."})),
        ]
    )
    off = OffClient(cache_dir=Path("/tmp/purecart-off-test"), opener=lambda url, timeout: {"status": 0})
    service = Service(catalog, index, knowledge, client, off=off)
    reply = service.apply_cart_command(
        [{"role": "user", "content": "add rolled oats to my cart"}],
        cart,
    )
    assert "Rolled Oats" in reply
    assert len(cart.lines) == 1
    assert cart.lines[0].quantity == 1
    add_product(cart, _skippy())
    reply = service.apply_cart_command(
        [{"role": "user", "content": "remove Skippy from my cart"}],
        cart,
    )
    assert "Skippy" in reply
    assert [line.name for line in cart.lines] == ["Rolled Oats"]
    assert client.calls[0]["tools"] is True


def test_certified_swap_comes_from_the_dataset():
    bad = _diet_cola()
    good = _sparkling_cola()
    assert bad.score.certified is False
    assert good.score.certified is True
    catalog, index, knowledge = _index([bad, good])
    off = OffClient(cache_dir=Path("/tmp/purecart-off-test"), opener=lambda url, timeout: {"status": 0})
    service = Service(catalog, index, knowledge, client=None, off=off)
    cart = ShoppingCart()
    line = add_product(cart, bad)
    alternative = service.certified_alternative(line)
    assert alternative is not None
    assert alternative.code == "502"
    assert alternative.score.certified
    swapped = replace_with_product(cart, line.key, alternative)
    assert swapped is not None
    assert swapped.barcode == "502"
    assert cart.lines[0].certified
