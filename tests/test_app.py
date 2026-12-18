"""The three pages render, and a missing key does not crash the app."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

from purecart.schemas import Card, CheckResult, GroceryList

APP = Path(__file__).resolve().parents[1] / "app.py"


def test_pages_render_and_the_missing_key_is_friendly(monkeypatch):
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    monkeypatch.delenv("XAI_MODEL", raising=False)
    app = AppTest.from_file(str(APP))
    app.run()
    assert not app.exception

    text = _visible(app)
    assert "Smart Cart" in text
    assert "Connect your Grok API key" in text
    assert "Not medical advice." in text

    app.sidebar.radio[0].set_value("Product Check").run()
    assert not app.exception
    assert "Product Check" in _visible(app)
    assert "Connect your Grok API key" in _visible(app)

    app.sidebar.radio[0].set_value("Fast Food Finder").run()
    assert not app.exception
    visible = _visible(app)
    assert "Fast Food Finder" in visible
    assert "fast-food rubric" in visible.lower()

    # Submitting without a key stays on the page and explains how to connect.
    app.sidebar.radio[0].set_value("Smart Cart").run()
    app.chat_input[0].set_value("oats for two weeks").run()
    assert not app.exception
    assert "Connect your Grok API key" in _visible(app)


def test_my_cart_renders_and_works_without_a_key(monkeypatch):
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    monkeypatch.delenv("XAI_MODEL", raising=False)
    suggestion = Card(
        id="111",
        name="Rolled Oats",
        brand="Quaker",
        group="grains and carbs",
        score=90,
        color="green",
        certified=True,
        ingredients="rolled oats",
    )
    checked = Card(
        id="555",
        name="Trail Mix",
        brand="Store",
        group="snacks",
        score=60,
        color="yellow",
        certified=False,
        ingredients="rolled oats, sea salt",
    )
    app = AppTest.from_file(str(APP))
    app.session_state["cart"] = GroceryList(intro="Oats.", items=[suggestion], days=7)
    app.session_state["check_result"] = CheckResult(kind="card", card=checked)
    app.run(timeout=30)
    assert not app.exception
    assert app.button(key="my_cart_toggle").label == "My Cart"
    assert "pc-cart-badge" in _visible(app)

    app = app.button(key="cart-add-111").click().run(timeout=30)
    assert not app.exception
    assert app.button(key="cart-add-111").label == "In cart (×1)"
    assert "Added" in _visible(app)
    assert app.session_state["my_cart"].lines[0].quantity == 1
    assert app.session_state["my_cart"].lines[0].barcode == "111"

    app = app.button(key="cart-add-111").click().run(timeout=30)
    assert app.button(key="cart-add-111").label == "In cart (×2)"
    assert len(app.session_state["my_cart"].lines) == 1
    assert app.session_state["my_cart"].lines[0].quantity == 2

    app = app.button(key="add-all-cart").click().run(timeout=30)
    assert app.session_state["my_cart_open"] is True
    assert app.session_state["nav_page"] is None
    assert app.session_state["my_cart"].lines[0].quantity == 3
    visible = _visible(app)
    # The saved list replaces Smart Cart. The generated list is not underneath.
    assert "Oats." not in visible
    assert "Describe how you want to eat" not in visible
    assert "3 items" in visible
    assert "Certified" in visible
    assert "average score" in visible
    assert app.button(key="my_cart_back").label == "← Back to Smart Cart"
    assert app.button(key="my_cart_toggle").label == "My Cart"
    assert "pc-cart-badge" in visible
    assert not _has_button(app, "add-all-cart")
    assert app.button(key="my-cart-clear").label == "Clear cart"
    assert app.button(key="mycart-dec-0").label == "−"
    assert app.button(key="mycart-inc-0").label == "+"
    assert app.button(key="mycart-remove-0").label == "Remove"
    assert app.button(key="my-cart-plan").label == "Meal plan from this cart"
    assert app.button(key="my-cart-recipes").label == "Recipes from this cart"
    assert app.download_button(key="my-cart-txt").label == "Download TXT"
    assert app.download_button(key="my-cart-csv").label == "Download CSV"
    assert any(item.label == "Copy shopping list" for item in app.expander)

    assert app.session_state["my_cart_note"] == ""
    app = app.button(key="my-cart-plan").click().run(timeout=30)
    assert not app.exception
    assert "Connect your Grok API key" in app.session_state["my_cart_note"]
    app = app.button(key="my-cart-recipes").click().run(timeout=30)
    assert not app.exception
    assert "Connect your Grok API key" in app.session_state["my_cart_note"]

    app = app.button(key="mycart-remove-0").click().run(timeout=30)
    assert app.session_state["my_cart"].lines == []
    assert "Nothing saved yet." in _visible(app)
    assert app.session_state["my_cart_open"] is True

    app = app.button(key="my_cart_back").click().run(timeout=30)
    assert not app.exception
    assert app.session_state["my_cart_open"] is False
    assert app.session_state["nav_page"] == "Smart Cart"
    assert "Oats." in _visible(app)
    assert "Nothing saved yet." not in _visible(app)
    assert not _has_button(app, "my-cart-clear")

    app = app.sidebar.radio[0].set_value("Product Check").run(timeout=30)
    assert not app.exception
    assert app.session_state["my_cart_open"] is False
    assert app.button(key="my_cart_toggle").label == "My Cart"
    assert "Look up a grocery product" in _visible(app)
    assert any(item.label == "Add an ingredient" for item in app.expander)
    app = app.button(key="add-ing-555-0").click().run(timeout=30)
    assert not app.exception
    line = app.session_state["my_cart"].lines[0]
    assert line.kind == "ingredient"
    assert line.name == "rolled oats"
    assert line.parent == "Trail Mix"
    assert line.quantity == 1
    app = app.button(key="add-ing-555-0").click().run(timeout=30)
    assert app.session_state["my_cart"].lines[0].quantity == 2
    assert app.button(key="add-ing-555-0").label == "In cart (×2)"
    app = app.button(key="check-add-555").click().run(timeout=30)
    assert any(item.name == "Trail Mix" and not item.certified for item in app.session_state["my_cart"].lines)

    app = app.button(key="my_cart_toggle").click().run(timeout=30)
    assert app.session_state["my_cart_open"] is True
    assert app.button(key="my_cart_back").label == "← Back to Product Check"
    assert "Look up a grocery product" not in _visible(app)
    assert not any(item.label == "Add an ingredient" for item in app.expander)
    assert any(button.label == "Swap for Certified" for button in app.button)
    app = app.button(key="my-cart-clear").click().run(timeout=30)
    assert app.session_state["my_cart"].lines == []
    assert app.session_state["my_cart_open"] is True

    app = app.sidebar.radio[0].set_value("Fast Food Finder").run(timeout=30)
    assert not app.exception
    assert app.session_state["my_cart_open"] is False
    assert app.button(key="my_cart_toggle").label == "My Cart"
    assert "Find the least processed" in _visible(app)
    assert not _has_button(app, "my-cart-clear")
    app = app.chat_input[0].set_value("remove Skippy from my cart").run(timeout=30)
    assert not app.exception
    assert "Connect your Grok API key" in _visible(app)
    assert app.session_state["my_cart"].lines == []


def test_my_cart_view_replaces_the_page_and_any_sidebar_page_leaves_it(monkeypatch):
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    monkeypatch.delenv("XAI_MODEL", raising=False)
    app = AppTest.from_file(str(APP))
    app.run()
    assert "Describe how you want to eat" in _visible(app)
    assert app.button(key="my_cart_toggle").label == "My Cart"
    assert "pc-cart-badge" in _visible(app)

    app = app.button(key="my_cart_toggle").click().run()
    assert not app.exception
    assert app.session_state["my_cart_open"] is True
    assert app.session_state["nav_page"] is None
    assert app.session_state["my_cart_return_page"] == "Smart Cart"
    visible = _visible(app)
    assert "Review saved items" in visible
    assert "Describe how you want to eat" not in visible
    assert "high protein snacks" not in visible
    assert "Nothing saved yet." in visible
    assert "Not medical advice." in visible
    assert app.button(key="my_cart_back").label == "← Back to Smart Cart"
    assert app.button(key="my_cart_toggle").label == "My Cart"
    assert len(app.chat_input) == 1

    # The page they came from is not selected, so clicking it is a real change.
    app = app.sidebar.radio[0].set_value("Smart Cart").run()
    assert not app.exception
    assert app.session_state["my_cart_open"] is False
    assert app.session_state["nav_page"] == "Smart Cart"
    assert "Describe how you want to eat" in _visible(app)
    assert "Nothing saved yet." not in _visible(app)
    assert not _has_button(app, "my_cart_back")

    app = app.sidebar.radio[0].set_value("Product Check").run()
    assert "Look up a grocery product" in _visible(app)
    assert app.button(key="my_cart_toggle").label == "My Cart"
    app = app.button(key="my_cart_toggle").click().run()
    assert app.session_state["my_cart_open"] is True
    assert app.session_state["my_cart_return_page"] == "Product Check"
    assert app.button(key="my_cart_back").label == "← Back to Product Check"
    assert "Look up a grocery product" not in _visible(app)
    assert "Packaged foods come from the dataset" not in _visible(app)

    app = app.sidebar.radio[0].set_value("Fast Food Finder").run()
    assert not app.exception
    assert app.session_state["my_cart_open"] is False
    assert app.session_state["nav_page"] == "Fast Food Finder"
    visible = _visible(app)
    assert "Find the least processed" in visible
    assert "fast-food rubric" in visible.lower()
    assert "Look up a grocery product" not in visible
    assert "Review saved items" not in visible
    assert app.button(key="my_cart_toggle").label == "My Cart"

    app = app.button(key="my_cart_toggle").click().run()
    assert app.button(key="my_cart_back").label == "← Back to Fast Food Finder"
    assert "Find the least processed" not in _visible(app)
    app = app.chat_input[0].set_value("add Greek yogurt to my cart").run()
    assert not app.exception
    assert app.session_state["my_cart_open"] is True
    assert "Connect your Grok API key" in _visible(app)
    assert "Find the least processed" not in _visible(app)

    app = app.button(key="my_cart_back").click().run()
    assert not app.exception
    assert app.session_state["my_cart_open"] is False
    assert app.session_state["nav_page"] == "Fast Food Finder"
    assert "Find the least processed" in _visible(app)
    assert not _has_button(app, "my_cart_back")
    assert app.button(key="my_cart_toggle").label == "My Cart"


def _has_button(app, key: str) -> bool:
    return any(button.key == key for button in app.button)


def _visible(app) -> str:
    chunks = []
    for block in (app.markdown, app.caption, app.header, app.text):
        for element in block:
            chunks.append(str(getattr(element, "value", "")))
    return "\n".join(chunks)
