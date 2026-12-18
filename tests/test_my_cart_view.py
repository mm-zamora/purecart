"""My Cart view routing. Decisions run against a plain dict, not a live app."""

from purecart.pages.common import resolve_main_view


def test_opening_my_cart_remembers_the_page_and_clears_the_radio():
    state = {
        "nav_page": "Product Check",
        "my_cart_open": True,
        "my_cart_just_opened": True,
        "my_cart_return_page": "Smart Cart",
    }
    assert resolve_main_view(state) == "my_cart"
    assert state["nav_page"] is None
    assert state["my_cart_return_page"] == "Product Check"
    assert state["my_cart_open"] is True
    assert state["my_cart_just_opened"] is False

    # The next run must stay in My Cart. A selected page would bounce closed.
    assert resolve_main_view(state) == "my_cart"
    assert state["my_cart_open"] is True
    assert state["nav_page"] is None


def test_clicking_the_page_my_cart_was_opened_from_leaves_it():
    state = {
        "nav_page": None,
        "my_cart_open": True,
        "my_cart_just_opened": False,
        "my_cart_return_page": "Smart Cart",
    }
    assert resolve_main_view(state) == "my_cart"

    state["nav_page"] = "Smart Cart"
    assert resolve_main_view(state) == "Smart Cart"
    assert state["my_cart_open"] is False
    assert state["my_cart_return_page"] == "Smart Cart"


def test_clicking_a_different_sidebar_page_leaves_my_cart_immediately():
    state = {
        "nav_page": "Fast Food Finder",
        "my_cart_open": True,
        "my_cart_just_opened": False,
        "my_cart_return_page": "Product Check",
    }
    assert resolve_main_view(state) == "Fast Food Finder"
    assert state["my_cart_open"] is False
    assert state["my_cart_just_opened"] is False
    assert state["my_cart_return_page"] == "Fast Food Finder"


def test_back_returns_to_the_page_my_cart_was_opened_from():
    state = {
        "nav_page": None,
        "my_cart_open": True,
        "my_cart_just_opened": False,
        "my_cart_leave_requested": True,
        "my_cart_return_page": "Fast Food Finder",
    }
    assert resolve_main_view(state) == "Fast Food Finder"
    assert state["my_cart_open"] is False
    assert state["my_cart_leave_requested"] is False
    assert state["nav_page"] == "Fast Food Finder"

    assert resolve_main_view(state) == "Fast Food Finder"
    assert state["my_cart_open"] is False


def test_closed_cart_follows_the_sidebar_page():
    state = {"nav_page": "Product Check", "my_cart_open": False, "my_cart_just_opened": False}
    assert resolve_main_view(state) == "Product Check"
    assert state["my_cart_open"] is False

    state["nav_page"] = "Smart Cart"
    assert resolve_main_view(state) == "Smart Cart"


def test_opening_without_a_page_selected_keeps_the_saved_return_page():
    state = {
        "nav_page": None,
        "my_cart_open": False,
        "my_cart_just_opened": True,
        "my_cart_return_page": "Product Check",
    }
    assert resolve_main_view(state) == "my_cart"
    assert state["my_cart_return_page"] == "Product Check"
    assert state["nav_page"] is None
