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
    # Day 1 in the fixture is one serving of each of nine foods except olive oil and water.
    # 150+100+90+160+30+110+160+30+170 = 1000
    assert totals.calories == 1000
    assert totals.protein_g == 64
    assert totals.estimated is True

    check = state["check_result"]
    assert check.card.data_source == "ai_estimate"
    assert check.card.certified is False
    assert "high fructose corn syrup" in check.card.disqualifiers
    assert check.alternatives

    orders = state["ff_result"].orders
    assert orders[0].score >= orders[-1].score
    assert all(order.data_source == "ai_estimate" for order in orders)
    assert orders[0].tip
