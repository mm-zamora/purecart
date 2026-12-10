"""The three pages render, and a missing key does not crash the app."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / "app.py"


def test_pages_render_and_the_missing_key_is_friendly(monkeypatch):
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    monkeypatch.delenv("XAI_MODEL", raising=False)
    app = AppTest.from_file(str(APP))
    app.run()
    assert not app.exception

    text = _visible(app)
    assert "Smart Cart" in text
    assert "Connect your Grok API key" in text
    assert "Not medical advice." in text

    app.sidebar.radio[0].set_value("Product Check").run()
    assert not app.exception
    assert "Product Check" in _visible(app)
    assert "Connect your Grok API key" in _visible(app)

    app.sidebar.radio[0].set_value("Fast Food Finder").run()
    assert not app.exception
    visible = _visible(app)
    assert "Fast Food Finder" in visible
    assert "fast-food rubric" in visible.lower()

    app.chat_input[0].set_value("Chipotle").run()
    assert not app.exception
    after = _visible(app)
    assert "Chicken bowl" in after
    assert "Published by Chipotle" in after

    # Submitting without a key stays on the page and explains how to connect.
    app.sidebar.radio[0].set_value("Smart Cart").run()
    app.chat_input[0].set_value("oats for two weeks").run()
    assert not app.exception
    assert "Connect your Grok API key" in _visible(app)


def _visible(app) -> str:
    chunks = []
    for block in (app.markdown, app.caption, app.header, app.text):
        for element in block:
            chunks.append(str(getattr(element, "value", "")))
    return "\n".join(chunks)
