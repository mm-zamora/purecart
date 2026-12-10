"""Certification rules, including the synonyms and E-numbers in config.py."""

import pytest

from purecart.scoring import score_product


def _score(ingredients, **kwargs):
    defaults = dict(
        nova_group=1,
        sugars_100g=0,
        added_sugars_100g=0,
        item_type="snack",
        name="Sample",
        category="crackers",
    )
    defaults.update(kwargs)
    return score_product(ingredients, **defaults)


@pytest.mark.parametrize(
    "ingredients, label",
    [
        ("water, aspartame", "aspartame"),
        ("water, nutrasweet", "aspartame"),
        ("water, sweetener (e951)", "aspartame"),
        ("water, sucralose", "sucralose"),
        ("water, splenda", "sucralose"),
        ("water, e955", "sucralose"),
        ("water, acesulfame k", "acesulfame K"),
        ("water, acesulfame-k", "acesulfame K"),
        ("water, acesulfame potassium", "acesulfame K"),
        ("water, e-950", "acesulfame K"),
        ("candy, red 40", "Red 40"),
        ("candy, red no. 40", "Red 40"),
        ("candy, allura red", "Red 40"),
        ("candy, e129", "Red 40"),
        ("candy, yellow 5", "Yellow 5"),
        ("candy, tartrazine", "Yellow 5"),
        ("candy, e102", "Yellow 5"),
        ("candy, yellow 6", "Yellow 6"),
        ("candy, sunset yellow", "Yellow 6"),
        ("candy, e110", "Yellow 6"),
        ("candy, blue 1", "Blue 1"),
        ("candy, brilliant blue", "Blue 1"),
        ("candy, e133", "Blue 1"),
        ("oil, partially hydrogenated soybean oil", "hydrogenated oil"),
        ("oil, fully hydrogenated rapeseed oil", "hydrogenated oil"),
        ("soda, high fructose corn syrup", "high fructose corn syrup"),
        ("soda, high-fructose corn syrup", "high fructose corn syrup"),
        ("soda, hfcs", "high fructose corn syrup"),
        ("soda, glucose-fructose syrup", "high fructose corn syrup"),
        ("cereal, bha", "BHA"),
        ("cereal, butylated hydroxyanisole", "BHA"),
        ("cereal, e320", "BHA"),
        ("cereal, bht", "BHT"),
        ("cereal, butylated hydroxytoluene", "BHT"),
        ("cereal, e321", "BHT"),
        ("cereal, tbhq", "TBHQ"),
        ("cereal, tert-butylhydroquinone", "TBHQ"),
        ("cereal, e319", "TBHQ"),
        ("bread, potassium bromate", "potassium bromate"),
        ("bread, bromated flour", "potassium bromate"),
        ("bread, e924", "potassium bromate"),
        ("milk, carrageenan", "carrageenan"),
        ("milk, e407", "carrageenan"),
    ],
)
def test_synonym_blocks_certification(ingredients, label):
    result = _score(ingredients)
    assert label in result.disqualifiers
    assert result.certified is False


def test_nitrite_blocks_meat_only():
    bacon = _score(
        "pork, water, salt, sodium nitrite",
        name="Bacon",
        category="bacon & sausage",
        item_type="protein",
    )
    assert "added nitrite or nitrate" in bacon.disqualifiers
    assert bacon.certified is False

    # Same additive in a non-meat is flagged, but it does not block the badge
    # on its own. The score may still land under 80 for other reasons.
    pickle = _score(
        "cucumbers, water, vinegar, salt, sodium nitrite",
        name="Pickles",
        category="salsa",
        item_type="condiment",
    )
    assert "added nitrite or nitrate" not in pickle.disqualifiers
    assert any(flag.label == "nitrite preservative" for flag in pickle.report.flags)


def test_nitrate_e_number_in_ham():
    ham = _score(
        "ham, water, salt, e250",
        name="Ham",
        category="ham & deli meat",
        item_type="protein",
    )
    assert "added nitrite or nitrate" in ham.disqualifiers


def test_negated_phrases_do_not_block():
    cases = [
        "canola oil, non-hydrogenated",
        "sunflower oil, no hydrogenated oils",
        "almonds, water. carrageenan-free",
        "tea, no high fructose corn syrup",
    ]
    for text in cases:
        result = _score(text, name="Plain", item_type="fat")
        assert result.disqualifiers == [], text


def test_a_clean_list_can_still_be_certified():
    result = _score(
        "dry roasted peanuts, sea salt",
        nova_group=2,
        sugars_100g=1.5,
        added_sugars_100g=0,
        item_type="protein",
        category="peanut butter",
        name="Peanut butter",
    )
    assert result.disqualifiers == []
    assert result.total >= 80
    assert result.certified


def test_one_blocker_keeps_a_high_score_from_being_certified():
    result = _score(
        "oats, water, sucralose",
        nova_group=1,
        item_type="grain",
        category="oats & oatmeal",
        name="Oats",
    )
    assert result.certified is False
    assert "sucralose" in result.disqualifiers


def test_bare_e_numbers_in_parentheses_still_count():
    # Some labels write "sweeteners (955, 950)" with no E prefix.
    result = _score(
        "carbonated water, colour (150d), preservative (211), sweeteners (955, 950)",
        item_type="drink",
        category="soda",
        name="Diet soda",
    )
    assert "sucralose" in result.disqualifiers
    assert "acesulfame K" in result.disqualifiers
    assert result.certified is False


def test_saccharin_lowers_the_score_but_is_not_a_certification_blocker():
    # The certification list names aspartame, sucralose, and acesulfame K.
    result = _score(
        "water, saccharin",
        nova_group=2,
        item_type="drink",
        category="soda",
        name="Diet soda",
    )
    assert result.disqualifiers == []
    assert any(flag.kind == "artificial" and "saccharin" in flag.label for flag in result.report.flags)
    assert result.ingredients < 100
