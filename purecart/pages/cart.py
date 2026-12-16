"""Smart Cart: a grocery list, then an optional meal plan."""

import re

import streamlit as st

from purecart.cart import daily_totals, plan_question, remove_item, swap_item
from purecart.config import GROUP_ORDER
from purecart.exports import grocery_csv, grocery_pdf, grocery_text
from purecart.grok_client import GrokError, MissingKeyError, get_api_key
from purecart.pages.common import (
    example_banner,
    get_service,
    key_banner,
    page_heading,
    render_card,
    show_note,
)

INTRO = "Describe how you want to eat, and I'll build a grocery list from real packaged products."


def _is_yes(text: str) -> bool:
    return bool(re.match(r"^\s*(yes|yeah|yep|sure|please|ok|okay)\b", text or "", re.I))


def render_cart() -> None:
    page_heading("Smart Cart", INTRO)
    example_banner()
    key_banner()
    show_note(st.session_state.get("cart_note", ""))

    for message in st.session_state.cart_messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    grocery = st.session_state.cart
    plan = st.session_state.plan
    if grocery is not None:
        _render_list(grocery, plan)

    prompt = st.chat_input("Low sugar groceries for 2 weeks. I shop at Walmart.")
    if not prompt:
        if grocery is None:
            st.caption("Try something like “high protein snacks and breakfasts for about a week.”")
        return

    st.session_state.cart_messages.append({"role": "user", "content": prompt})
    st.session_state.cart_note = ""
    if not get_api_key():
        st.session_state.cart_note = MissingKeyError().message
        st.rerun()
    try:
        with st.spinner("Building the list… The first search indexes the dataset and can take a minute."):
            service = get_service()
        if _is_yes(prompt) and grocery is not None and grocery.items and plan is None:
            built = service.build_plan(grocery, st.session_state.cart_messages)
            st.session_state.plan = built
            reply = "Here's a day-by-day plan using only the list. Totals are added up in the app."
        else:
            prefs = st.session_state.get("preferences", [])
            built_cart = service.build_cart(st.session_state.cart_messages, preferences=prefs)
            st.session_state.cart = built_cart
            st.session_state.plan = None
            st.session_state.swap_for = None
            st.session_state.recipes = None
            reply = built_cart.intro or "Here's the list."
        st.session_state.cart_messages.append({"role": "assistant", "content": reply})
    except GrokError as exc:
        st.session_state.cart_note = exc.message
    st.rerun()


def _render_list(grocery, plan) -> None:
    if grocery.items and not grocery.question and plan is None:
        grocery.question = plan_question(grocery.days)
    if grocery.intro and not st.session_state.cart_messages:
        st.markdown(grocery.intro)
    grouped = {group: [] for group in GROUP_ORDER}
    for card in grocery.items:
        grouped.setdefault(card.group, []).append(card)
    if not grocery.items:
        st.caption("Nothing certified matched that request yet.")
    for group, cards in grouped.items():
        if not cards:
            continue
        st.markdown(f'<p class="pc-group">{group.capitalize()}</p>', unsafe_allow_html=True)
        for card in cards:
            render_card(card)
            remove_col, swap_col, _rest = st.columns([1, 1, 2])
            if remove_col.button("Remove", key=f"rm-{card.id}"):
                grocery, plan = remove_item(grocery, plan, card.id)
                st.session_state.cart = grocery
                st.session_state.plan = plan
                st.rerun()
            if swap_col.button("Swap", key=f"swap-{card.id}"):
                st.session_state.swap_for = card.id
            if st.session_state.swap_for == card.id:
                _swap_box(card.id)

    if grocery.combos:
        st.markdown('<p class="pc-group">Mix and match</p>', unsafe_allow_html=True)
        by_id = {card.id: card for card in grocery.items}
        for combo in grocery.combos:
            names = [by_id[item_id].name for item_id in combo.item_ids if item_id in by_id]
            st.markdown(f"**{combo.name}**")
            st.caption(", ".join(names) + (f" — {combo.note}" if combo.note else ""))

    if grocery.items and plan is None and grocery.question:
        st.markdown(f"**{grocery.question}**")
        yes, no = st.columns(2)
        if yes.button("Yes, build the plan", key="build-plan"):
            _build_plan(grocery)
        if no.button("Not now", key="skip-plan"):
            grocery.question = ""
            st.session_state.cart = grocery
            st.rerun()

    if plan is not None and plan.days:
        _render_plan(grocery, plan)

    if grocery.items:
        if st.button("Generate recipes from this list", key="gen-recipes"):
            _build_recipes(grocery)
        recipes = st.session_state.get("recipes")
        if recipes and recipes.recipes:
            _render_recipes(recipes)

    if grocery.items:
        _downloads(grocery, plan)


def _swap_box(item_id: str) -> None:
    with st.spinner("Looking for a cleaner option…"):
        service = get_service()
    product = service.catalog.get(item_id)
    if product is None:
        st.caption("That item isn't in the dataset anymore.")
        return
    options = service.index.alternatives(product, limit=3)
    if not options:
        st.caption("No cleaner certified alternative turned up in this category.")
        return
    labels = {f"{item.name} · {item.brand} · {item.score.total}": item for item in options}
    choice = st.selectbox("Swap with", list(labels), key=f"pick-{item_id}")
    if st.button("Use this instead", key=f"use-{item_id}"):
        swap_item(st.session_state.cart, st.session_state.plan, item_id, labels[choice])
        st.session_state.swap_for = None
        st.rerun()


def _build_plan(grocery) -> None:
    st.session_state.cart_messages.append({"role": "user", "content": "Yes, please build the meal plan."})
    if not get_api_key():
        st.session_state.cart_note = MissingKeyError().message
        st.rerun()
    try:
        with st.spinner("Building the plan…"):
            service = get_service()
            plan = service.build_plan(grocery, st.session_state.cart_messages)
        st.session_state.plan = plan
        st.session_state.cart_messages.append(
            {
                "role": "assistant",
                "content": "Here's a day-by-day plan using only the list. Totals are added up in the app.",
            }
        )
        st.session_state.cart_note = ""
    except GrokError as exc:
        st.session_state.cart_note = exc.message
    st.rerun()


def _build_recipes(grocery) -> None:
    if not get_api_key():
        st.session_state.cart_note = MissingKeyError().message
        st.rerun()
    try:
        with st.spinner("Generating recipes…"):
            service = get_service()
            recipes = service.build_recipes(grocery, st.session_state.cart_messages)
        st.session_state.recipes = recipes
        st.session_state.cart_note = ""
    except GrokError as exc:
        st.session_state.cart_note = exc.message
    st.rerun()


def _render_plan(grocery, plan) -> None:
    st.markdown('<p class="pc-group">Meal plan</p>', unsafe_allow_html=True)
    st.caption("Daily totals add up the per-serving numbers on each item. They are not a second guess from the model.")
    by_id = {card.id: card for card in grocery.items}
    for day in plan.days:
        totals = daily_totals(day, by_id)
        label = f"{day.title} · {totals.calories:.0f} kcal"
        with st.expander(label):
            for slot in ("breakfast", "lunch", "dinner", "snacks"):
                uses = getattr(day, slot)
                if not uses:
                    continue
                st.markdown(f"**{slot.capitalize()}**")
                for use in uses:
                    card = by_id.get(use.id)
                    name = card.name if card else use.id
                    st.write(f"{name} × {use.servings:g}")
            st.caption(totals.caption)
            if day.note:
                st.write(day.note)


def _render_recipes(recipes) -> None:
    st.markdown('<p class="pc-group">Recipes</p>', unsafe_allow_html=True)
    st.caption("Generated from items on your list.")
    for recipe in recipes.recipes:
        with st.expander(recipe.name):
            if recipe.ingredients:
                st.markdown("**Ingredients**")
                for ing in recipe.ingredients:
                    st.write(f"• {ing}")
            if recipe.steps:
                st.markdown("**Steps**")
                for i, step in enumerate(recipe.steps, 1):
                    st.write(f"{i}. {step}")
            if recipe.note:
                st.caption(recipe.note)


def _downloads(grocery, plan) -> None:
    csv_data = grocery_csv(grocery, plan)
    pdf_data = grocery_pdf(grocery, plan)
    left, right = st.columns(2)
    left.download_button(
        "Download CSV",
        data=csv_data,
        file_name="purecart-list.csv",
        mime="text/csv",
    )
    right.download_button(
        "Download PDF",
        data=pdf_data,
        file_name="purecart-list.pdf",
        mime="application/pdf",
    )
    with st.expander("Copy the list"):
        st.code(grocery_text(grocery, plan), language=None)
