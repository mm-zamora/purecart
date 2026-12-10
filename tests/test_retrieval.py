"""Search blends names with a FAISS index. The embedder here is the test double."""

from purecart.catalog import Catalog, get_catalog, product_from_fields
from purecart.knowledge import KnowledgeBase, chunk_markdown
from purecart.retrieval import HashEmbedder, ProductIndex


def test_chunks_follow_the_headings():
    text = (
        "# Notes\n\n"
        "> RAG source: this file is split into chunks, embedded, and retrieved to ground PureCart's explanations.\n\n"
        "Intro paragraph.\n\n## Aspartame\n\nAspartame is E951.\n\n## BHA\n\nBHA is E320.\n"
    )
    chunks = chunk_markdown(text, "notes.md", size=500)
    titles = [chunk.title for chunk in chunks]
    assert "Aspartame" in titles
    assert "BHA" in titles
    blob = " ".join(chunk.text for chunk in chunks).lower()
    assert "rag source" not in blob


def test_real_notes_drop_the_rag_label():
    from purecart.paths import KNOWLEDGE_DIR

    for path in KNOWLEDGE_DIR.glob("*.md"):
        if path.name.lower() == "readme.md":
            continue
        chunks = chunk_markdown(path.read_text(encoding="utf-8"), path.name)
        assert chunks
        blob = " ".join(chunk.text for chunk in chunks).lower()
        assert "rag source" not in blob


def test_additive_lookup_uses_the_index():
    knowledge = KnowledgeBase(HashEmbedder())
    knowledge.build()
    notes = knowledge.lookup(["aspartame"])
    assert notes
    blob = " ".join(note["title"] + " " + note["text"] for note in notes).lower()
    assert "aspartame" in blob


def test_skippy_search_and_peanut_butter_is_ambiguous():
    catalog = get_catalog()
    # Name match, no embedding model. The semantic index is covered below.
    index = ProductIndex(catalog, embedder=None)
    hits = index.search("Skippy peanut butter", limit=5)
    assert any("skippy" in hit.brand.lower() for hit in hits)

    # A tiny shelf, so ambiguity does not depend on embedding noise.
    shelf = Catalog(
        [
            product_from_fields(
                code="1",
                name="Creamy Peanut Butter",
                brand="Skippy",
                category="peanut butter",
                ingredients="roasted peanuts, sugar, salt",
                nova=2,
                sugars_100g=6,
                added_sugars_100g=5,
            ),
            product_from_fields(
                code="2",
                name="Creamy Peanut Butter",
                brand="Jif",
                category="peanut butter",
                ingredients="roasted peanuts, sugar, salt",
                nova=2,
                sugars_100g=6,
                added_sugars_100g=5,
            ),
            product_from_fields(
                code="3",
                name="Creamy Peanut Butter",
                brand="Santa Cruz",
                category="peanut butter",
                ingredients="roasted peanuts, salt",
                nova=2,
                sugars_100g=2,
                added_sugars_100g=0,
            ),
        ]
    )
    small = ProductIndex(shelf, embedder=HashEmbedder())
    small.build()
    assert small.semantic
    broad = small.search("peanut butter", limit=8)
    assert small.is_ambiguous("peanut butter", broad)
    named = small.search("Skippy peanut butter", limit=5)
    assert named[0].brand == "Skippy"
    assert not small.is_ambiguous("Skippy peanut butter", named)


def test_certified_filter_drops_blocked_products():
    catalog = get_catalog()
    index = ProductIndex(catalog, embedder=HashEmbedder())
    index.build()
    hits = index.search("cola soda", limit=8, certified_only=True)
    assert all(hit.score.certified for hit in hits)
