"""Product Check: a grocery item from the dataset, or an estimate when it isn't there."""

import streamlit as st

from purecart.grok_client import GrokError
from purecart.my_cart import looks_like_cart_command
from purecart.pages.common import (
    example_banner,
    get_service,
    key_banner,
    page_heading,
    render_card,
    show_note,
)
from purecart.pages.mycart import (
    handle_cart_command,
    render_add_control,
    render_ingredient_adds,
)

INTRO = "Look up a grocery product or a restaurant item and see how it scores."


def render_check() -> None:
    page_heading("Product Check", INTRO)
    example_banner()
    key_banner()
    show_note(st.session_state.get("check_note", ""))

    for message in st.session_state.check_messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    result = st.session_state.check_result
    if result is not None:
        _show_result(result)

    prompt = st.chat_input("Skippy peanut butter, or a McDonald's Big Mac")
    if not prompt:
        if result is None:
            st.caption("Packaged foods come from the dataset. Restaurant items need a Grok key and are labeled as estimates.")
        return

    _lookup(prompt)


def _lookup(prompt: str) -> None:
    if looks_like_cart_command(prompt):
        handle_cart_command(prompt, st.session_state.check_messages, "check_note")
    st.session_state.check_messages.append({"role": "user", "content": prompt})
    st.session_state.check_note = ""
    try:
        with st.spinner("Looking that up… The first search indexes the dataset and can take a minute."):
            service = get_service()
            result = service.check_product(prompt, st.session_state.check_messages)
        st.session_state.check_result = result
        if result.kind == "clarify":
            reply = result.message
        elif result.kind == "missing":
            reply = result.message
        elif result.card is not None:
            reply = f"{result.card.name} scores {result.card.score} out of 100."
        else:
            reply = "I couldn't find a clear match."
        st.session_state.check_messages.append({"role": "assistant", "content": reply})
    except GrokError as exc:
        st.session_state.check_note = exc.message
    st.rerun()


def _show_result(result) -> None:
    if result.kind == "missing":
        show_note(result.message)
        return
    if result.kind == "clarify":
        st.markdown(f"**{result.message}**")
        for card in result.choices:
            render_card(card)
            render_add_control(card, key=f"check-choice-{card.id}")
            label = f"Use {card.name} · {card.brand}"
            if st.button(label, key=f"choice-{card.id}"):
                _lookup(f"{card.brand} {card.name}")
        return
    if result.message:
        show_note(result.message)
    if result.card is not None:
        render_card(result.card)
        render_add_control(result.card, key=f"check-add-{result.card.id}")
        render_ingredient_adds(result.card)
    if result.alternatives:
        st.markdown('<p class="pc-group">Cleaner options</p>', unsafe_allow_html=True)
        for card in result.alternatives:
            render_card(card)
            render_add_control(card, key=f"check-alt-{card.id}")
    st.caption("Highlighted ingredients are the ones the rules flagged.")
