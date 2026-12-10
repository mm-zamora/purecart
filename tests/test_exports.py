"""Downloads are real files, not a screenshot of the list."""

from purecart.cart import card_from_product
from purecart.catalog import product_from_fields
from purecart.exports import grocery_csv, grocery_pdf, grocery_text
from purecart.schemas import GroceryList


def _list():
    product = product_from_fields(
        code="111",
        name="Rolled Oats",
        brand="Quaker",
        category="oats & oatmeal",
        ingredients="rolled oats",
        nova=1,
        sugars_100g=1,
        added_sugars_100g=0,
    )
    card = card_from_product(product, quantity="1 canister", reason="Plain oats")
    return GroceryList(intro="Oats.", items=[card], days=7, question="Want a plan?")


def test_csv_and_text_include_the_product():
    grocery = _list()
    csv_text = grocery_csv(grocery)
    assert "Rolled Oats" in csv_text
    assert "score" in csv_text.splitlines()[0]
    plain = grocery_text(grocery)
    assert "Rolled Oats" in plain
    assert "Not medical advice." in plain


def test_pdf_starts_with_the_pdf_header():
    pdf = grocery_pdf(_list())
    assert pdf.startswith(b"%PDF")
