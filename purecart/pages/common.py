"""Shared layout: theme, product card, and the cached search index."""

import html

import streamlit as st

from purecart.grok_client import build_client, get_api_key
from purecart.my_cart import ShoppingCart
from purecart.preferences import DIET_LABELS, DIET_OPTIONS
from purecart.service import Service

# Sidebar pages. My Cart is a view, not one of these radios.
PAGES = ("Smart Cart", "Product Check", "Fast Food Finder")

CSS = """
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

html, body, [class*="css"] {
  font-family: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
  color: #1a2e28;
}
.stApp {
  background: #f7f8f6;
}
.block-container {
  max-width: 780px;
  padding-top: 2.25rem;
  padding-bottom: 5rem;
}
h1 {
  font-weight: 700;
  letter-spacing: -0.03em;
  color: #0d2b22;
  margin-bottom: 0.3rem;
  font-size: 2.25rem;
}
.pc-intro {
  color: #5f736c;
  font-size: 1.1rem;
  line-height: 1.55;
  margin: 0 0 1.6rem;
}
.pc-card {
  background: #ffffff;
  border: 1px solid #e4ebe7;
  border-radius: 20px;
  padding: 1.25rem 1.35rem 1.1rem;
  margin: 0.65rem 0 0.3rem;
  box-shadow: 0 1px 3px rgba(13, 43, 34, 0.04), 0 4px 12px rgba(13, 43, 34, 0.03);
  transition: box-shadow 0.2s ease, transform 0.15s ease;
}
.pc-card:hover {
  box-shadow: 0 4px 12px rgba(13, 43, 34, 0.06), 0 12px 24px rgba(13, 43, 34, 0.05);
  transform: translateY(-2px);
}
.pc-name {
  font-size: 1.18rem;
  font-weight: 600;
  color: #0d2b22;
  margin: 0;
  line-height: 1.35;
}
.pc-brand, .pc-reason, .pc-source, .pc-qty {
  color: #6b7c76;
  margin: 0.22rem 0;
  font-size: 0.9rem;
}
.pc-pills {
  display: flex;
  gap: 0.45rem;
  flex-wrap: wrap;
  margin: 0.7rem 0 0.55rem;
}
.pill {
  border-radius: 999px;
  padding: 0.2rem 0.75rem;
  font-size: 0.78rem;
  font-weight: 600;
  letter-spacing: 0.01em;
}
.pill-green { background: #d1fae5; color: #065f46; }
.pill-yellow { background: #fef3c7; color: #92400e; }
.pill-red { background: #fee2e2; color: #991b1b; }
.pill-cert { background: #059669; color: #ffffff; }
.pill-muted { background: #f3f4f6; color: #4b5563; font-weight: 500; }
.pc-macros {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 0.55rem;
  margin: 0.6rem 0 0.45rem;
}
.pc-macro {
  background: #f9fafb;
  border-radius: 14px;
  padding: 0.5rem 0.6rem;
  border: 1px solid #eef2f0;
}
.pc-macro b {
  display: block;
  font-size: 1.05rem;
  font-weight: 600;
  color: #0d2b22;
}
.pc-macro span {
  color: #6b7c76;
  font-size: 0.72rem;
  font-weight: 500;
}
.pc-ings {
  font-size: 0.93rem;
  line-height: 1.55;
  color: #374151;
  margin: 0.55rem 0;
}
.flag-bad {
  background: #fee2e2;
  border-radius: 4px;
  padding: 0 0.2rem;
}
.flag-watch {
  background: #fef3c7;
  border-radius: 4px;
  padding: 0 0.2rem;
}
.pc-why {
  margin: 0.55rem 0 0.3rem;
  color: #1f2937;
  line-height: 1.5;
}
.pc-tip {
  background: #ecfdf5;
  border: 1px solid #d1fae5;
  border-radius: 14px;
  padding: 0.6rem 0.8rem;
  margin: 0.55rem 0 0.3rem;
  color: #065f46;
  font-size: 0.92rem;
}
.pc-group {
  margin: 1.6rem 0 0.35rem;
  font-weight: 600;
  color: #059669;
  font-size: 1.06rem;
  letter-spacing: -0.01em;
}
.pc-banner {
  background: #ecfdf5;
  border: 1px solid #a7f3d0;
  border-radius: 16px;
  padding: 0.9rem 1.05rem;
  color: #065f46;
  margin: 0.4rem 0 1.2rem;
  line-height: 1.5;
}
.pc-foot {
  color: #9ca3af;
  font-size: 0.78rem;
  text-align: center;
  margin-top: 2.75rem;
}
section[data-testid="stSidebar"] {
  background: #f9faf9;
  border-right: 1px solid #e5ebe8;
}
section[data-testid="stSidebar"] h3 {
  color: #0d2b22;
  font-weight: 600;
}
.stButton > button {
  border-radius: 12px;
  border: 1px solid #d1d5db;
  background: #ffffff;
  color: #374151;
  font-weight: 500;
  padding: 0.4rem 1rem;
  transition: all 0.15s ease;
}
.stButton > button:hover {
  background: #f9fafb;
  border-color: #9ca3af;
  box-shadow: 0 1px 2px rgba(0,0,0,0.05);
}
.stTextInput > div > div > input,
.stSelectbox > div > div,
.stMultiSelect > div > div {
  border-radius: 12px;
}
.pc-cart-summary {
  color: #5f736c;
  font-size: 0.92rem;
  margin: 0.15rem 0 0.75rem;
}
.pc-cart-qty {
  text-align: center;
  margin: 0.35rem 0 0;
  font-size: 1.05rem;
  font-weight: 600;
  color: #0d2b22;
}
.st-key-my_cart_back {
  margin: 0 0 0.15rem;
}
.st-key-my_cart_back [data-testid="stButton"] button {
  background: transparent !important;
  border: none !important;
  color: #059669 !important;
  box-shadow: none !important;
  padding: 0.1rem 0.4rem 0.1rem 0 !important;
}
.st-key-my_cart_back [data-testid="stButton"] button:hover {
  background: #ecfdf5 !important;
  border: none !important;
  color: #047857 !important;
}
.st-key-my_cart_back [data-testid="stButton"] button p {
  font-size: 0.95rem !important;
  font-weight: 600 !important;
  color: #059669 !important;
}
.pc-cart-badge {
  position: absolute;
  top: -0.28rem;
  right: -0.18rem;
  z-index: 2;
  min-width: 1.15rem;
  height: 1.15rem;
  padding: 0 0.28rem;
  border-radius: 999px;
  background: #059669;
  color: #ffffff;
  font-size: 0.68rem;
  font-weight: 700;
  line-height: 1.15rem;
  text-align: center;
  box-shadow: 0 0 0 2px #ffffff;
  pointer-events: none;
}
.stElementContainer:has(.pc-cart-badge) {
  position: fixed !important;
  top: 3.25rem;
  right: 0.95rem;
  z-index: 1000003;
  width: 4.8rem !important;
  height: 0 !important;
  min-height: 0 !important;
  margin: 0 !important;
  padding: 0 !important;
  overflow: visible !important;
  pointer-events: none;
}
.st-key-my_cart_toggle {
  position: fixed !important;
  top: 3.45rem;
  right: 1rem;
  z-index: 1000002;
  width: 4.85rem !important;
  margin: 0 !important;
}
.st-key-my_cart_toggle [data-testid="stButton"] button {
  width: 4.85rem !important;
  min-height: 4.35rem !important;
  height: auto !important;
  border-radius: 16px !important;
  border: 1px solid #d7ebe3 !important;
  background: #ffffff !important;
  color: #0d2b22 !important;
  box-shadow: 0 8px 22px rgba(13, 43, 34, 0.1);
  padding: 0.4rem 0.3rem 0.38rem !important;
}
.st-key-my_cart_toggle button [data-has-shortcut] {
  display: flex !important;
  flex-direction: column !important;
  align-items: center !important;
  justify-content: center !important;
  gap: 0.02rem !important;
}
.st-key-my_cart_toggle [data-testid="stIconMaterial"] {
  font-size: 1.35rem !important;
  color: #059669;
  width: 1.35rem;
  height: 1.35rem;
}
.st-key-my_cart_toggle [data-testid="stButton"] p {
  font-size: 0.72rem !important;
  font-weight: 600 !important;
  color: #0d2b22 !important;
  margin: 0 !important;
  line-height: 1.15 !important;
  text-align: center;
}
@media (max-width: 640px) {
  .pc-macros { grid-template-columns: repeat(2, 1fr); }
  .block-container { padding-left: 1rem; padding-right: 1rem; }
  h1 { font-size: 1.85rem; }
  .st-key-my_cart_toggle { top: 3.15rem; right: 0.55rem; }
  .stElementContainer:has(.pc-cart-badge) { top: 2.95rem; right: 0.5rem; }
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
        "my_cart": ShoppingCart(),
        "my_cart_open": False,
        "my_cart_just_opened": False,
        "my_cart_leave_requested": False,
        "my_cart_return_page": "Smart Cart",
        "my_cart_messages": [],
        "nav_page": "Smart Cart",
        "my_cart_note": "",
        "my_cart_flash": "",
        "my_cart_recipes": None,
        "my_cart_recipes_intro": "",
        "my_cart_plan": None,
        "my_cart_plan_cards": None,
        "list_recipes": None,
        "list_recipes_intro": "",
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def open_my_cart_view() -> None:
    """Show My Cart instead of the current page on the next view resolution."""
    st.session_state.my_cart_open = True
    st.session_state.my_cart_just_opened = True


def request_leave_my_cart() -> None:
    """Return to the page My Cart was opened from, on the next view resolution."""
    st.session_state.my_cart_leave_requested = True


def resolve_main_view(state) -> str:
    """Choose the main area: one sidebar page, or the dedicated My Cart view.

    Opening My Cart clears the Pages radio. The next click on any page,
    including the page the shopper came from, leaves My Cart. A cleared
    radio is None, which Streamlit allows when that value is set explicitly.
    """
    if state.get("my_cart_leave_requested"):
        state["my_cart_leave_requested"] = False
        state["my_cart_open"] = False
        state["my_cart_just_opened"] = False
        page = _page_or_default(state.get("my_cart_return_page"))
        state["my_cart_return_page"] = page
        state["nav_page"] = page
        return page

    if state.get("my_cart_just_opened"):
        nav = state.get("nav_page")
        if nav in PAGES:
            state["my_cart_return_page"] = nav
        elif state.get("my_cart_return_page") not in PAGES:
            state["my_cart_return_page"] = "Smart Cart"
        state["my_cart_just_opened"] = False
        state["my_cart_open"] = True
        state["nav_page"] = None
        return "my_cart"

    if state.get("my_cart_open"):
        nav = state.get("nav_page")
        if nav in PAGES:
            state["my_cart_open"] = False
            state["my_cart_just_opened"] = False
            state["my_cart_return_page"] = nav
            return nav
        return "my_cart"

    nav = state.get("nav_page")
    if nav in PAGES:
        return nav
    page = _page_or_default(state.get("my_cart_return_page"))
    state["nav_page"] = page
    return page


def _page_or_default(page) -> str:
    if page in PAGES:
        return page
    return "Smart Cart"


def sidebar() -> str:
    view = resolve_main_view(st.session_state)
    st.sidebar.markdown("### PureCart")
    st.sidebar.caption("Shop a little cleaner.")
    st.sidebar.radio(
        "Pages",
        list(PAGES),
        label_visibility="collapsed",
        key="nav_page",
    )
    if view == "my_cart":
        st.sidebar.caption("Select a page to leave My Cart.")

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

    st.sidebar.markdown("---")
    if get_api_key():
        st.sidebar.caption("🤖 Grok agent ready")
    else:
        st.sidebar.caption("No Grok key yet. Dataset search still works.")
    return view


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
