"""PureCart, a Streamlit app with three pages and a dedicated My Cart view.

Run it with: streamlit run app.py
"""

import os

os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
os.environ.setdefault("OMP_NUM_THREADS", "1")

import streamlit as st

from purecart.example import maybe_load_example
from purecart.pages.cart import render_cart
from purecart.pages.check import render_check
from purecart.pages.common import apply_theme, footer, init_state, sidebar
from purecart.pages.fastfood import render_fast_food
from purecart.pages.mycart import render_my_cart_chrome, render_my_cart_view

st.set_page_config(page_title="PureCart", page_icon="🌿", layout="centered")
apply_theme()
init_state()
maybe_load_example()
render_my_cart_chrome()

view = sidebar()
if view == "my_cart":
    render_my_cart_view()
elif view == "Smart Cart":
    render_cart()
elif view == "Product Check":
    render_check()
else:
    render_fast_food()

footer()
