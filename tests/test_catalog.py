"""The grocery extract loads, and certification is selective."""

from purecart.catalog import get_catalog, load_catalog
from purecart.config import CATEGORY_META


def test_every_category_has_a_place_in_the_cart():
    catalog = get_catalog()
    assert len(catalog) > 7000
    categories = {product.category for product in catalog.products}
    missing = categories - set(CATEGORY_META)
    assert not missing


def test_plain_rice_is_certified_and_cola_is_not():
    catalog = get_catalog()
    rice = next(
        product
        for product in catalog.products
        if product.name.lower() == "jasmine thai fragrant rice" and "mahatma" in product.brand.lower()
    )
    assert rice.score.certified
    assert rice.group == "grains and carbs"

    cola = next(
        product
        for product in catalog.products
        if product.code == "5449000054227"
    )
    assert "high fructose corn syrup" in cola.score.disqualifiers
    assert cola.score.certified is False


def test_certification_is_not_everyone_and_not_no_one():
    catalog = get_catalog()
    rate = sum(product.score.certified for product in catalog.products) / len(catalog)
    assert 0.08 < rate < 0.55


def test_skippy_is_in_the_dataset():
    catalog = get_catalog()
    skippy = [product for product in catalog.products if "skippy" in product.brand.lower()]
    assert skippy
    assert any(product.category == "peanut butter" for product in skippy)


def test_load_catalog_can_take_an_explicit_path(tmp_path):
    target = tmp_path / "products.csv"
    target.write_text(
        "code,product_name,brands,category,ingredients_text,nova_group,sugars_100g,added-sugars_100g,quantity,unique_scans_n,stores\n"
        "1,Rolled Oats,Quaker,oats & oatmeal,rolled oats,1,1,0,500 g,10,\n",
        encoding="utf-8",
    )
    catalog = load_catalog(target)
    assert len(catalog) == 1
    assert catalog.get("1").score.certified
