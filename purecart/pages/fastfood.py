"""Fast Food Finder: a few realistic orders, scored on the restaurant rubric."""

import streamlit as st

from purecart.cart import fast_food_note
from purecart.exports import orders_text
from purecart.fallback_orders import local_fast_food, no_key_message
from purecart.grok_client import GrokError, get_api_key
from purecart.my_cart import looks_like_cart_command
from purecart.pages.common import (
    example_banner,
    get_service,
    key_banner,
    page_heading,
    render_card,
    show_note,
)
from purecart.pages.mycart import handle_cart_command

INTRO = "Find the least processed things you can actually order at a chain."


def render_fast_food() -> None:
    page_heading("Fast Food Finder", INTRO)
    st.caption(fast_food_note())
    example_banner()
    key_banner()
    show_note(st.session_state.get("ff_note", ""))

    for message in st.session_state.ff_messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    result = st.session_state.ff_result
    if result is not None:
        _show_result(result)

    prompt = st.chat_input("Chipotle, Chick-fil-A, McDonald's…")
    if not prompt:
        if result is None:
            st.caption(
                "Chipotle, McDonald's, Chick-fil-A, Wendy's, Burger King, Taco Bell, "
                "Subway, Starbucks, Panera, and Dunkin' show orders here without a key."
            )
        return

    if looks_like_cart_command(prompt):
        handle_cart_command(prompt, st.session_state.ff_messages, "ff_note")
    st.session_state.ff_messages.append({"role": "user", "content": prompt})
    st.session_state.ff_note = ""
    ready = local_fast_food(prompt) if not get_api_key() else None
    if ready is None and not get_api_key():
        st.session_state.ff_note = no_key_message()
        st.rerun()
    try:
        if ready is not None:
            result = ready
        else:
            with st.spinner("Checking the menu…"):
                service = get_service()
                result = service.find_fast_food(prompt, st.session_state.ff_messages)
        st.session_state.ff_result = result
        count = len(result.orders)
        reply = f"Here are {count} orders at {result.restaurant}, ranked on the fast-food rubric."
        if count == 0:
            reply = result.note
        st.session_state.ff_messages.append({"role": "assistant", "content": reply})
    except GrokError as exc:
        st.session_state.ff_note = exc.message
    st.rerun()


def _show_result(result) -> None:
    if result.note:
        st.markdown(result.note)
    total = len(result.orders)
    for index, card in enumerate(result.orders, start=1):
        rank = f"{index} of {total} on this menu" if total else ""
        render_card(card, rank=rank)
    if result.orders:
        with st.expander("Copy the orders"):
            st.code(orders_text(result), language=None)
        st.caption("Highlighted ingredients are the ones the rules flagged.")
