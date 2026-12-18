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
    assert app.session_state["my_cart"].lines[0].quantity == 3
    visible = _visible(app)
    assert "3 items" in visible
    assert "Certified" in visible
    assert "average score" in visible
    assert app.button(key="my-cart-clear").label == "Clear cart"
    assert app.download_button(key="my-cart-txt").label == "Download TXT"
    assert app.download_button(key="my-cart-csv").label == "Download CSV"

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

    app = app.sidebar.radio[0].set_value("Product Check").run(timeout=30)
    assert not app.exception
    assert app.button(key="my_cart_toggle").label == "My Cart"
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

    app = app.button(key="my-cart-clear").click().run(timeout=30)
    assert app.session_state["my_cart"].lines == []

    app = app.sidebar.radio[0].set_value("Fast Food Finder").run(timeout=30)
    assert not app.exception
    assert app.button(key="my_cart_toggle").label == "My Cart"
    app = app.chat_input[0].set_value("remove Skippy from my cart").run(timeout=30)
    assert not app.exception
    assert "Connect your Grok API key" in _visible(app)
    assert app.session_state["my_cart"].lines == []


def _visible(app) -> str:
    chunks = []
    for block in (app.markdown, app.caption, app.header, app.text):
        for element in block:
            chunks.append(str(getattr(element, "value", "")))
    return "\n".join(chunks)
