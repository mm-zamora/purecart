"""My Cart: a saved list that opens as its own view."""

import html

import streamlit as st

from purecart.cart import daily_totals
from purecart.grok_client import GrokError, MissingKeyError, get_api_key
from purecart.my_cart import (
    add_card,
    add_cards,
    add_ingredient,
    change_quantity,
    clear_cart,
    export_csv,
    export_text,
    find_line,
    grouped_lines,
    ingredient_parts,
    quantity_of,
    remove_line,
    replace_with_product,
    summary_line,
)
from purecart.pages.common import (
    PAGES,
    get_service,
    open_my_cart_view,
    page_heading,
    request_leave_my_cart,
    show_note,
)


def render_my_cart_chrome() -> None:
    """Top-right cart button and live count. Drawn on every page."""
    cart = st.session_state.my_cart
    count = sum(int(line.quantity) for line in cart.lines)
    st.markdown(
        f'<div class="pc-cart-badge">{count}</div>',
        unsafe_allow_html=True,
    )
    if st.button(
        "My Cart",
        icon=":material/shopping_cart:",
        key="my_cart_toggle",
        help="Open My Cart",
        width="stretch",
    ):
        open_my_cart_view()
        st.rerun()


def render_my_cart_view() -> None:
    """The saved list, alone. The page it was opened from is not drawn under it."""
    origin = st.session_state.get("my_cart_return_page") or "Smart Cart"
    if origin not in PAGES:
        origin = "Smart Cart"
    if st.button(f"← Back to {origin}", key="my_cart_back"):
        request_leave_my_cart()
        st.rerun()
    page_heading(
        "My Cart",
        "Review saved items, change quantities, and take the list with you.",
    )
    _render_panel(st.session_state.my_cart)
    _render_cart_chat()


def render_add_control(card, *, key: str) -> None:
    """Button for one product card. The label shows when it is already saved."""
    cart = st.session_state.my_cart
    barcode = card.id if str(card.id).isdigit() else ""
    qty = quantity_of(cart, barcode=barcode, name=card.name)
    label = f"In cart (×{qty})" if qty else "Add to cart"
    if st.button(label, key=key):
        line = add_card(cart, card)
        st.session_state.my_cart_flash = line.key
        st.rerun()
    line = find_line(cart, barcode=barcode, name=card.name)
    if line is not None and st.session_state.get("my_cart_flash") == line.key:
        st.caption("Added")


def render_add_all(cards) -> None:
    if not cards:
        return
    if st.button("Add all to cart", key="add-all-cart"):
        add_cards(st.session_state.my_cart, cards)
        st.session_state.my_cart_flash = "all"
        open_my_cart_view()
        st.rerun()
    if st.session_state.get("my_cart_flash") == "all":
        st.caption("Added")


def render_ingredient_adds(card) -> None:
    parts = ingredient_parts(getattr(card, "ingredients", ""))
    if not parts:
        return
    cart = st.session_state.my_cart
    flash = st.session_state.get("my_cart_flash") or ""
    just_added = False
    for name in parts:
        line = find_line(cart, name=name)
        if line is not None and line.key == flash:
            just_added = True
            break
    with st.expander("Add an ingredient", expanded=just_added):
        for index, name in enumerate(parts):
            qty = quantity_of(cart, name=name)
            label = f"In cart (×{qty})" if qty else "Add"
            name_col, button_col = st.columns([5, 1.5])
            name_col.markdown(
                f'<p class="pc-ings">{html.escape(name)}</p>',
                unsafe_allow_html=True,
            )
            if button_col.button(label, key=f"add-ing-{card.id}-{index}"):
                line = add_ingredient(cart, name, parent=card.name)
                if line is not None:
                    st.session_state.my_cart_flash = line.key
                st.rerun()
            line = find_line(cart, name=name)
            if line is not None and st.session_state.get("my_cart_flash") == line.key:
                button_col.caption("Added")


def handle_cart_command(prompt: str, messages: list, note_key: str) -> None:
    """Chat add/remove. Without a key this explains how to connect one."""
    messages.append({"role": "user", "content": prompt})
    if not get_api_key():
        st.session_state[note_key] = MissingKeyError().message
        st.rerun()
    try:
        with st.spinner("Updating My Cart…"):
            service = get_service()
            reply = service.apply_cart_command(messages, st.session_state.my_cart)
        messages.append({"role": "assistant", "content": reply})
        st.session_state[note_key] = ""
        open_my_cart_view()
        st.session_state.my_cart_note = ""
    except GrokError as exc:
        st.session_state[note_key] = exc.message
    st.rerun()


def _render_cart_chat() -> None:
    messages = st.session_state.my_cart_messages
    for message in messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
    prompt = st.chat_input("Add Greek yogurt to my cart, or remove Skippy")
    if prompt:
        handle_cart_command(prompt, messages, "my_cart_note")


def _render_panel(cart) -> None:
    st.markdown(
        f'<p class="pc-cart-summary">{html.escape(summary_line(cart))}</p>',
        unsafe_allow_html=True,
    )
    show_note(st.session_state.get("my_cart_note", ""))
    if st.button("Clear cart", key="my-cart-clear"):
        clear_cart(cart)
        st.session_state.my_cart_flash = ""
        st.session_state.my_cart_note = ""
        st.session_state.my_cart_recipes = None
        st.session_state.my_cart_recipes_intro = ""
        st.session_state.my_cart_plan = None
        st.session_state.my_cart_plan_cards = None
        st.rerun()
    if not cart.lines:
        st.caption("Nothing saved yet. Add products from Smart Cart or Product Check.")
    else:
        indexes = {id(line): index for index, line in enumerate(cart.lines)}
        for aisle, group in grouped_lines(cart):
            st.markdown(
                f'<p class="pc-group">{html.escape(aisle.capitalize())}</p>',
                unsafe_allow_html=True,
            )
            for line in group:
                _render_line(cart, line, indexes[id(line)])
        _render_actions(cart)
    st.caption("In the chat: “add Greek yogurt to my cart” or “remove Skippy from my cart.”")
    _render_generated()


def _render_line(cart, line, index: int) -> None:
    color = line.color if line.color in {"green", "yellow", "red"} else "muted"
    score = "—" if line.score is None else str(line.score)
    pills = [f'<span class="pill pill-{color}">{html.escape(score)}</span>']
    if line.certified:
        pills.append('<span class="pill pill-cert">Certified</span>')
    brand = f'<p class="pc-brand">{html.escape(line.brand)}</p>' if line.brand else ""
    extra = ""
    if line.kind == "ingredient":
        source = f"From {line.parent}" if line.parent else "Ingredient"
        extra = f'<p class="pc-qty">{html.escape(source)}</p>'
    st.markdown(
        '<div class="pc-card">'
        f'<p class="pc-name">{html.escape(line.name)}</p>'
        f"{brand}"
        f'<div class="pc-pills">{"".join(pills)}</div>'
        f"{extra}"
        "</div>",
        unsafe_allow_html=True,
    )
    minus, count, plus, remove, swap = st.columns([1, 1, 1, 1.3, 2])
    if minus.button("−", key=f"mycart-dec-{index}"):
        change_quantity(cart, line.key, -1)
        st.rerun()
    count.markdown(
        f'<p class="pc-cart-qty">{line.quantity}</p>',
        unsafe_allow_html=True,
    )
    if plus.button("+", key=f"mycart-inc-{index}"):
        change_quantity(cart, line.key, 1)
        st.rerun()
    if remove.button("Remove", key=f"mycart-remove-{index}"):
        remove_line(cart, line.key)
        st.rerun()
    if not line.certified and swap.button("Swap for Certified", key=f"mycart-swap-{index}"):
        _swap(cart, line)


def _swap(cart, line) -> None:
    try:
        with st.spinner("Looking for a cleaner option…"):
            service = get_service()
        product = service.certified_alternative(line)
    except Exception:
        st.session_state.my_cart_note = (
            "I couldn't look up a swap just now. Try again in a moment."
        )
        st.rerun()
    if product is None:
        st.session_state.my_cart_note = (
            "No Certified alternative turned up in the dataset for that item."
        )
        st.rerun()
    replace_with_product(cart, line.key, product)
    st.session_state.my_cart_note = f"Swapped in {product.name}."
    st.rerun()


def _render_actions(cart) -> None:
    plan_col, recipe_col = st.columns(2)
    if plan_col.button("Meal plan from this cart", key="my-cart-plan"):
        _generate_plan(cart)
    if recipe_col.button("Recipes from this cart", key="my-cart-recipes"):
        _generate_recipes(cart)
    text = export_text(cart)
    csv_data = export_csv(cart)
    txt_col, csv_col = st.columns(2)
    txt_col.download_button(
        "Download TXT",
        data=text,
        file_name="my-cart.txt",
        mime="text/plain",
        key="my-cart-txt",
    )
    csv_col.download_button(
        "Download CSV",
        data=csv_data,
        file_name="my-cart.csv",
        mime="text/csv",
        key="my-cart-csv",
    )
    with st.expander("Copy shopping list"):
        st.code(text, language=None)


def _needs_key() -> bool:
    if get_api_key():
        return False
    st.session_state.my_cart_note = MissingKeyError().message
    st.rerun()
    return True


def _generate_plan(cart) -> None:
    _needs_key()
    try:
        with st.spinner("Building a meal plan from My Cart…"):
            service = get_service()
            cards, plan = service.plan_from_saved_cart(cart, days=3)
        st.session_state.my_cart_plan_cards = cards
        st.session_state.my_cart_plan = plan
        st.session_state.my_cart_note = ""
    except GrokError as exc:
        st.session_state.my_cart_note = exc.message
    st.rerun()


def _generate_recipes(cart) -> None:
    _needs_key()
    try:
        with st.spinner("Writing recipes from My Cart…"):
            service = get_service()
            intro, recipes = service.recipes_from_saved_cart(cart)
        st.session_state.my_cart_recipes_intro = intro
        st.session_state.my_cart_recipes = recipes
        st.session_state.my_cart_note = ""
    except GrokError as exc:
        st.session_state.my_cart_note = exc.message
    st.rerun()


def _render_generated() -> None:
    plan = st.session_state.get("my_cart_plan")
    cards = st.session_state.get("my_cart_plan_cards") or []
    if plan is not None and getattr(plan, "days", None):
        st.markdown('<p class="pc-group">Meal plan</p>', unsafe_allow_html=True)
        st.caption("Daily totals add up the per-serving numbers on each saved item.")
        by_id = {card.id: card for card in cards}
        for day in plan.days:
            totals = daily_totals(day, by_id)
            with st.expander(f"{day.title} · {totals.calories:.0f} kcal"):
                for slot in ("breakfast", "lunch", "dinner", "snacks"):
                    uses = getattr(day, slot)
                    if not uses:
                        continue
                    bits = []
                    for use in uses:
                        card = by_id.get(use.id)
                        name = card.name if card else use.id
                        bits.append(f"{name} × {use.servings:g}")
                    st.write(f"**{slot.capitalize()}:** " + ", ".join(bits))
                st.caption(totals.caption)
                if day.note:
                    st.write(day.note)
    recipes = st.session_state.get("my_cart_recipes") or []
    if recipes:
        st.markdown('<p class="pc-group">Recipes</p>', unsafe_allow_html=True)
        intro = st.session_state.get("my_cart_recipes_intro") or ""
        if intro:
            st.write(intro)
        for recipe in recipes:
            label = recipe.title
            if recipe.totals.counted:
                label += f" · {recipe.totals.calories:.0f} kcal"
            with st.expander(label):
                if recipe.note:
                    st.write(recipe.note)
                for use in recipe.uses:
                    st.write(f"{use.name} × {use.servings:g}")
                for index, step in enumerate(recipe.steps, start=1):
                    st.write(f"{index}. {step}")
                st.caption(recipe.totals.caption)
