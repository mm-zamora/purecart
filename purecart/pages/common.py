"""Shared layout: theme, product card, and the cached search index."""

import html

import streamlit as st

from purecart.grok_client import build_client, get_api_key
from purecart.preferences import DIET_LABELS, DIET_OPTIONS
from purecart.service import Service

CSS = """
@import url('https://fonts.googleapis.com/css2?family=Nunito:wght@400;600;700&display=swap');

html, body, [class*="css"] {
  font-family: "Nunito", "Segoe UI", sans-serif;
}
.stApp {
  background: #f6f5f1;
}
.block-container {
  max-width: 740px;
  padding-top: 1.5rem;
  padding-bottom: 4rem;
}
h1 {
  font-weight: 700;
  letter-spacing: -0.03em;
  color: #1e2a24;
  margin-bottom: 0.2rem;
}
.pc-intro {
  color: #5c6b63;
  font-size: 1.05rem;
  margin: 0 0 1rem;
}
.pc-card {
  background: #ffffff;
  border: 1px solid #e3e6df;
  border-radius: 16px;
  padding: 1rem 1.1rem 0.85rem;
  margin: 0.4rem 0 0.15rem;
  box-shadow: 0 1px 2px rgba(36, 48, 40, 0.04);
}
.pc-name {
  font-size: 1.12rem;
  font-weight: 700;
  color: #1e2a24;
  margin: 0;
  line-height: 1.3;
}
.pc-brand, .pc-reason, .pc-source, .pc-qty {
  color: #66756c;
  margin: 0.15rem 0;
  font-size: 0.92rem;
}
.pc-pills {
  display: flex;
  gap: 0.35rem;
  flex-wrap: wrap;
  margin: 0.55rem 0 0.45rem;
}
.pill {
  border-radius: 999px;
  padding: 0.12rem 0.62rem;
  font-size: 0.8rem;
  font-weight: 700;
}
.pill-green { background: #e4f0e3; color: #2c6a38; }
.pill-yellow { background: #f8f0d8; color: #8a6812; }
.pill-red { background: #f8e4e1; color: #9a3d34; }
.pill-cert { background: #6f8f72; color: #ffffff; }
.pill-muted { background: #eef1ec; color: #4e5c54; font-weight: 600; }
.pc-macros {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 0.4rem;
  margin: 0.45rem 0 0.35rem;
}
.pc-macro {
  background: #f6f7f4;
  border-radius: 10px;
  padding: 0.35rem 0.45rem;
}
.pc-macro b {
  display: block;
  font-size: 0.98rem;
  color: #243028;
}
.pc-macro span {
  color: #6a776f;
  font-size: 0.72rem;
}
.pc-ings {
  font-size: 0.92rem;
  line-height: 1.45;
  color: #314038;
  margin: 0.45rem 0;
}
.flag-bad {
  background: #f6d5d1;
  border-radius: 4px;
  padding: 0 0.18rem;
}
.flag-watch {
  background: #f6e7c8;
  border-radius: 4px;
  padding: 0 0.18rem;
}
.pc-why {
  margin: 0.45rem 0 0.2rem;
  color: #243028;
  line-height: 1.45;
}
.pc-tip {
  background: #f3f6f1;
  border-radius: 10px;
  padding: 0.45rem 0.6rem;
  margin: 0.45rem 0 0.2rem;
  color: #243028;
}
.pc-group {
  margin: 1.15rem 0 0.2rem;
  font-weight: 700;
  color: #3f6b4e;
  font-size: 1.02rem;
}
.pc-banner {
  background: #eef3ea;
  border: 1px solid #d5e3d4;
  border-radius: 12px;
  padding: 0.7rem 0.9rem;
  color: #2c4034;
  margin: 0.2rem 0 0.9rem;
  line-height: 1.4;
}
.pc-foot {
  color: #8a938c;
  font-size: 0.8rem;
  text-align: center;
  margin-top: 2.2rem;
}
section[data-testid="stSidebar"] {
  background: #eef2ea;
}
section[data-testid="stSidebar"] h3 {
  color: #2f4a38;
}
@media (max-width: 640px) {
  .pc-macros { grid-template-columns: repeat(2, 1fr); }
  .block-container { padding-left: 0.9rem; padding-right: 0.9rem; }
}
"""


def apply_theme() -> None:
    st.markdown(f"<style>{CSS}</style>", unsafe_allow_html=True)


def init_state() -> None:
    defaults = {
        "cart_messages": [],
        "cart": None,
        "plan": None,
        "cart_note": "",
        "check_messages": [],
        "check_result": None,
        "check_note": "",
        "ff_messages": [],
        "ff_result": None,
        "ff_note": "",
        "swap_for": None,
        "example_loaded": False,
        "preferences": [],
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def sidebar() -> str:
    st.sidebar.markdown("### PureCart")
    st.sidebar.caption("Shop a little cleaner.")
    page = st.sidebar.radio(
        "Pages",
        ["Smart Cart", "Product Check", "Fast Food Finder"],
        label_visibility="collapsed",
    )

    st.sidebar.markdown("---")
    st.sidebar.markdown("**Dietary preferences**")
    st.sidebar.caption("Filters applied to Smart Cart and product suggestions.")
    selected = st.sidebar.multiselect(
        "Preferences",
        options=DIET_OPTIONS,
        default=st.session_state.get("preferences", []),
        format_func=lambda k: DIET_LABELS.get(k, k),
        label_visibility="collapsed",
        key="prefs_widget",
    )
    st.session_state.preferences = selected

    if get_api_key():
        st.sidebar.caption("Grok key found.")
    else:
        st.sidebar.caption("No Grok key yet. Dataset search still works.")
    return page


def show_note(text: str) -> None:
    if text:
        st.markdown(f'<div class="pc-banner">{html.escape(text)}</div>', unsafe_allow_html=True)


def example_banner() -> None:
    if not st.session_state.get("example_loaded"):
        return
    show_note(
        "Saved example, not a live reply. Scores are still computed from the ingredient list. "
        "Nutrition on packaged items is Open Food Facts when we have it."
    )


def key_banner() -> None:
    if st.session_state.get("example_loaded"):
        return
    if get_api_key():
        return
    show_note(
        "Connect your Grok API key to build lists, explain products, and estimate restaurant items. "
        "Set XAI_API_KEY in your environment, or add it under Secrets on Streamlit Community Cloud. "
        "You can still look up packaged foods in the dataset."
    )


def footer() -> None:
    st.markdown('<p class="pc-foot">Not medical advice.</p>', unsafe_allow_html=True)


def page_heading(title: str, intro: str) -> None:
    st.markdown(f"# {title}")
    st.markdown(f'<p class="pc-intro">{html.escape(intro)}</p>', unsafe_allow_html=True)


@st.cache_resource(show_spinner=False)
def load_resources():
    from purecart.catalog import get_catalog
    from purecart.knowledge import KnowledgeBase
    from purecart.retrieval import ProductIndex

    catalog = get_catalog()
    index = ProductIndex(catalog)
    index.build()
    knowledge = KnowledgeBase(index.embedder)
    knowledge.build()
    return catalog, index, knowledge


def get_service() -> Service:
    catalog, index, knowledge = load_resources()
    return Service(catalog, index, knowledge, build_client())


def render_card(card, rank: str = "") -> None:
    pills = [f'<span class="pill pill-{card.color}">{card.score}</span>']
    if card.certified:
        pills.append('<span class="pill pill-cert">Certified</span>')
    else:
        pills.append('<span class="pill pill-muted">Not certified</span>')
    if card.macros.source == "estimate":
        pills.append('<span class="pill pill-muted">Estimate</span>')
    if card.confidence == "low":
        pills.append('<span class="pill pill-muted">Low confidence</span>')
    if rank:
        pills.append(f'<span class="pill pill-muted">{html.escape(rank)}</span>')

    bits = [
        '<div class="pc-card">',
        f'<p class="pc-name">{html.escape(card.name)}</p>',
        f'<p class="pc-brand">{html.escape(card.brand)}</p>',
        f'<div class="pc-pills">{"".join(pills)}</div>',
    ]
    if card.quantity:
        bits.append(f'<p class="pc-qty">For this list: {html.escape(card.quantity)}</p>')
    if card.reason:
        bits.append(f'<p class="pc-reason">{html.escape(card.reason)}</p>')
    bits.append(_macros_html(card.macros))
    if card.sugar_line:
        bits.append(f'<p class="pc-source">{html.escape(card.sugar_line)}</p>')
    if card.macro_line and card.macro_line not in {card.sugar_line, card.macros.source_label}:
        bits.append(f'<p class="pc-source">{html.escape(card.macro_line)}</p>')
    bits.append(_source_html(card))
    bits.append(f'<p class="pc-ings">{card.ingredients_html}</p>')
    if card.why:
        bits.append(f'<p class="pc-why">{html.escape(card.why)}</p>')
    if card.tip:
        tip = f"<b>Try this:</b> {html.escape(card.tip)}"
        if card.tip_score is not None:
            tip += f" Score after the change: {card.tip_score}."
        if card.tip_delta:
            tip += " " + html.escape(card.tip_delta)
        bits.append(f'<p class="pc-tip">{tip}</p>')
    if (
        card.data_source == "open_food_facts"
        and card.macros.source not in {"open_food_facts", ""}
        and card.macros.source != "unavailable"
    ):
        bits.append('<p class="pc-source">Ingredients from Open Food Facts</p>')
    bits.append("</div>")
    st.markdown("".join(bits), unsafe_allow_html=True)


def _source_html(card) -> str:
    macros = card.macros
    if macros is None or not macros.source_label:
        if card.data_source == "open_food_facts":
            return '<p class="pc-source">Open Food Facts</p>'
        return ""
    lines = [f'<p class="pc-source">{html.escape(macros.source_label)}</p>']
    url = macros.source_url or ""
    if macros.source != "estimate" and (url.startswith("https://") or url.startswith("http://")):
        if " " not in url and '"' not in url:
            host = url.split("/")[2] if url.count("/") >= 2 else url
            lines.append(
                f'<p class="pc-source">Source: <a href="{html.escape(url)}">{html.escape(host)}</a></p>'
            )
    return "".join(lines)


def _macros_html(macros) -> str:
    if macros is None or macros.calories is None:
        return ""
    cells = []
    for attr, label, unit, places in (
        ("calories", "Calories", "kcal", 0),
        ("protein_g", "Protein", "g", 1),
        ("carbs_g", "Carbs", "g", 1),
        ("fat_g", "Fat", "g", 1),
        ("fiber_g", "Fiber", "g", 1),
        ("sugar_g", "Sugar", "g", 1),
        ("sodium_mg", "Sodium", "mg", 0),
    ):
        value = getattr(macros, attr)
        if value is None:
            continue
        number = f"{value:.0f}" if places == 0 else f"{value:.1f}"
        cells.append(
            f'<div class="pc-macro"><b>{number}</b><span>{label} · {unit}</span></div>'
        )
    serving = ""
    if macros.serving:
        serving = f'<p class="pc-source">Per serving: {html.escape(macros.serving)}</p>'
    return serving + f'<div class="pc-macros">{"".join(cells)}</div>'
