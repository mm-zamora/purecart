"""Load a saved reply so the three pages can be reviewed without an API key.

Turn it on with ?example=1 or PURECART_EXAMPLE=1. Scores are still computed here.
The prose, quantities, and per-serving guesses are the saved reply.
"""

import os

from purecart.paths import ROOT
from purecart.schemas import ModelCart, ModelCheck, ModelFastFood, ModelPlan

FIXTURES = ROOT / "tests" / "fixtures"


def example_requested() -> bool:
    if os.environ.get("PURECART_EXAMPLE") == "1":
        return True
    try:
        import streamlit as st

        return st.query_params.get("example") == "1"
    except Exception:
        return False


def load_example_state(catalog):
    """Build the session values for a saved cart, product check, and fast-food reply."""
    from purecart.cart import card_from_estimate, clean_macros, hydrate_cart, hydrate_plan
    from purecart.service import Service

    cart_model = ModelCart.model_validate_json((FIXTURES / "example_cart.json").read_text())
    plan_model = ModelPlan.model_validate_json((FIXTURES / "example_plan.json").read_text())
    check_model = ModelCheck.model_validate_json((FIXTURES / "example_check.json").read_text())
    food_model = ModelFastFood.model_validate_json((FIXTURES / "example_fast_food.json").read_text())

    grocery = hydrate_cart(
        cart_model,
        catalog,
        "low sugar high protein groceries for about 2 weeks, I shop at Walmart",
        "walmart",
        14,
    )
    plan = hydrate_plan(plan_model, grocery.items)
    check = Service(catalog, None, None, None)._from_estimate(check_model, "McDonald's Big Mac")

    orders = []
    for raw in food_model.orders:
        macros = clean_macros(raw.model_dump(), raw.serving)
        tip_macros = clean_macros(
            {
                "calories": raw.tip_calories,
                "protein_g": raw.tip_protein_g,
                "carbs_g": raw.tip_carbs_g,
                "fat_g": raw.tip_fat_g,
                "fiber_g": raw.tip_fiber_g,
                "sugar_g": raw.tip_sugar_g,
                "sodium_mg": raw.tip_sodium_mg,
            },
            raw.tip_serving,
        )
        orders.append(
            card_from_estimate(
                name=raw.name,
                brand=food_model.restaurant,
                ingredients=raw.ingredients,
                why=raw.why,
                item_type=raw.item_type or "meal",
                macros=macros,
                rubric="fast_food",
                tip=raw.tip,
                tip_ingredients=raw.tip_ingredients,
                tip_macros=tip_macros,
            )
        )
    orders.sort(key=lambda card: -card.score)
    from purecart.schemas import FastFoodResult

    fast_food = FastFoodResult(
        restaurant=food_model.restaurant,
        note=food_model.note,
        orders=orders,
    )
    return {
        "cart": grocery,
        "plan": plan,
        "cart_messages": [
            {
                "role": "user",
                "content": "Low sugar, high protein groceries for about 2 weeks. I shop at Walmart.",
            },
            {"role": "assistant", "content": grocery.intro},
            {"role": "user", "content": "Yes, please build the meal plan."},
            {
                "role": "assistant",
                "content": "Here's a few days of that list. The totals are added up from the per-serving estimates.",
            },
        ],
        "check_result": check,
        "check_messages": [
            {"role": "user", "content": "McDonald's Big Mac"},
            {
                "role": "assistant",
                "content": f"{check.card.name} scores {check.card.score} out of 100. This one is an estimate.",
            },
        ],
        "ff_result": fast_food,
        "ff_messages": [
            {"role": "user", "content": "Chipotle"},
            {
                "role": "assistant",
                "content": "Here are 3 orders at Chipotle, ranked on the fast-food rubric.",
            },
        ],
    }


def maybe_load_example() -> None:
    import streamlit as st

    if st.session_state.get("example_loaded"):
        return
    if not example_requested():
        return
    from purecart.catalog import get_catalog

    state = load_example_state(get_catalog())
    for key, value in state.items():
        st.session_state[key] = value
    st.session_state.example_loaded = True
