"""The saved example is real products plus a reply, and the totals still add up."""

from purecart.cart import daily_totals
from purecart.catalog import get_catalog
from purecart.example import load_example_state


def test_saved_example_uses_certified_products_and_python_totals():
    state = load_example_state(get_catalog())
    grocery = state["cart"]
    assert len(grocery.items) >= 8
    assert all(item.certified for item in grocery.items)
    assert all(item.data_source == "open_food_facts" for item in grocery.items)
    assert "Walmart" in grocery.intro or "walmart" in grocery.intro.lower()

    by_id = {item.id: item for item in grocery.items}
    day = state["plan"].days[0]
    totals = daily_totals(day, by_id)
    manual_calories = 0.0
    for slot in ("breakfast", "lunch", "dinner", "snacks"):
        for use in getattr(day, slot):
            card = by_id[use.id]
            if card.macros.calories is not None:
                manual_calories += card.macros.calories * use.servings
    assert totals.calories == manual_calories
    assert totals.calories > 0

    check = state["check_result"]
    assert check.card.data_source == "estimate"
    assert check.card.macros.source_label == "Estimate"
    assert not check.card.macros.source_url
    assert check.card.certified is False
    assert "high fructose corn syrup" in check.card.disqualifiers
    assert check.alternatives

    orders = state["ff_result"].orders
    assert orders[0].score >= orders[-1].score
    assert all(order.macros.source == "estimate" for order in orders)
    assert all(not order.macros.source_url for order in orders)
    assert orders[0].tip
