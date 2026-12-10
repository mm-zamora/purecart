"""Turn an ingredient list into the flags the score and the card both use."""

import re
from dataclasses import dataclass, field

from purecart.config import (
    DISQUALIFIERS,
    MARKERS,
    MEAT_CATEGORIES,
    MEAT_WORDS,
    SUGAR_IGNORE,
    SWEETENERS,
)


@dataclass
class Flag:
    kind: str
    label: str
    term: str


@dataclass
class IngredientReport:
    parts: list[str] = field(default_factory=list)
    flags: list[Flag] = field(default_factory=list)

    @property
    def ingredient_count(self) -> int:
        return len(self.parts)

    def of_kind(self, kind: str) -> list[Flag]:
        return [flag for flag in self.flags if flag.kind == kind]

    @property
    def disqualifiers(self) -> list[str]:
        return [flag.label for flag in self.of_kind("disqualifier")]


def split_ingredients(text: str) -> list[str]:
    """Split on commas and semicolons, but not inside parentheses."""
    parts, current, depth = [], "", 0
    for char in str(text or ""):
        if char in "([{":
            depth += 1
        elif char in ")]}":
            depth = max(0, depth - 1)
        if char in ",;" and depth == 0:
            parts.append(current)
            current = ""
        else:
            current += char
    parts.append(current)
    cleaned = [part.strip(" .*") for part in parts]
    return [part for part in cleaned if part]


def looks_like_meat(name: str = "", category: str = "", ingredients: str = "") -> bool:
    if category in MEAT_CATEGORIES:
        return True
    text = f"{name} {ingredients}"
    for word in MEAT_WORDS:
        if re.search(rf"\b{re.escape(word)}\b", text, flags=re.IGNORECASE):
            return True
    return False


def _term_pattern(term: str) -> re.Pattern:
    body = re.escape(term.lower()).replace(r"\ ", r"[\s-]+")
    return re.compile(r"(?<![a-z])" + body + r"(?:e?s)?(?![a-z])")


def _negated(text: str, start: int, end: int) -> bool:
    """True when the label is saying the ingredient is absent."""
    prefix = text[max(0, start - 20) : start]
    suffix = text[end : end + 8]
    if re.search(r"(?:non[\s-]*|no\s+|without\s+|free of\s+)$", prefix):
        return True
    if re.match(r"[\s-]*free\b", suffix):
        return True
    return False


def _first_positive(pattern: re.Pattern, text: str):
    for match in pattern.finditer(text):
        if not _negated(text, match.start(), match.end()):
            return match
    return None


_COMPILED_DISQUALIFIERS = []
for _item in DISQUALIFIERS:
    compiled = [re.compile(pattern, re.IGNORECASE) for pattern in _item["patterns"]]
    _COMPILED_DISQUALIFIERS.append(( _item, compiled))

_COMPILED_MARKERS = [
    (label, re.compile(pattern, re.IGNORECASE), light)
    for label, pattern, light in MARKERS
]

_IGNORE_PATTERNS = [_term_pattern(term) for term in sorted(SUGAR_IGNORE, key=len, reverse=True)]

# These three are certification blockers, so the sweetener pass should not
# also record them as a second flag.
_CERT_ARTIFICIAL = {
    "aspartame",
    "sucralose",
    "acesulfame",
    "acesulfame k",
    "acesulfame potassium",
}

# Longest phrase first across every group, so "coconut sugar" is claimed
# before the bare word "sugar".
_SWEETENER_PATTERNS = []
_sweetener_terms = [
    (kind, term) for kind, terms in SWEETENERS.items() for term in terms
]
for _kind, _term in sorted(_sweetener_terms, key=lambda item: -len(item[1])):
    _SWEETENER_PATTERNS.append((_kind, _term, _term_pattern(_term)))


def _blank(pattern: re.Pattern, text: str) -> str:
    return pattern.sub(lambda match: " " * len(match.group(0)), text)


def analyze_ingredients(
    text: str,
    *,
    name: str = "",
    category: str = "",
    is_meat: bool | None = None,
) -> IngredientReport:
    """Flag sweeteners, ultra-processed markers, and certification blockers.

    A phrase like "carrageenan-free" or "no hydrogenated oils" does not count.
    Nitrites only block certification when the product is a meat; otherwise
    they are recorded as an ordinary preservative.
    """
    raw = str(text or "")
    lowered = raw.lower()
    report = IngredientReport(parts=split_ingredients(raw))
    if not lowered.strip():
        return report

    if is_meat is None:
        is_meat = looks_like_meat(name, category, raw)

    seen = set()

    def add(kind: str, label: str, term: str) -> None:
        key = (kind, label)
        if key in seen:
            return
        seen.add(key)
        report.flags.append(Flag(kind=kind, label=label, term=term.lower()))

    for item, patterns in _COMPILED_DISQUALIFIERS:
        match = None
        for pattern in patterns:
            match = _first_positive(pattern, lowered)
            if match:
                break
        if not match:
            continue
        if item.get("only_meat") and not is_meat:
            add("marker", "nitrite preservative", match.group(0))
            continue
        add("disqualifier", item["label"], match.group(0))

    # Sweeteners: blank "no sugar added" and similar, then longest term first
    # so "coconut sugar" is not also counted as plain sugar.
    sweetener_text = " " + lowered + " "
    for pattern in _IGNORE_PATTERNS:
        sweetener_text = _blank(pattern, sweetener_text)
    for kind, term, pattern in _SWEETENER_PATTERNS:
        match = pattern.search(sweetener_text)
        if not match:
            continue
        sweetener_text = _blank(pattern, sweetener_text)
        if kind == "artificial":
            if term in _CERT_ARTIFICIAL or term.startswith("acesulfame"):
                continue
            add("artificial", term, match.group(0))
            continue
        add(kind, term, match.group(0))

    blocked_terms = {flag.term for flag in report.flags if flag.kind == "disqualifier"}
    for label, pattern, light in _COMPILED_MARKERS:
        match = _first_positive(pattern, lowered)
        if not match:
            continue
        # Don't double-count something the certification list already caught.
        if any(piece in match.group(0).lower() for piece in blocked_terms):
            continue
        add("light_marker" if light else "marker", label, match.group(0))

    return report


def highlight_ingredient_html(report: IngredientReport) -> str:
    """Escape the ingredient list and mark flagged parts."""
    import html

    if not report.parts:
        return html.escape("Ingredients not listed.")

    bad = [flag.term for flag in report.flags if flag.kind == "disqualifier"]
    watch = [
        flag.term
        for flag in report.flags
        if flag.kind not in {"disqualifier", "natural"}
    ]

    def klass(part: str) -> str:
        low = part.lower()
        if _any_term(low, bad):
            return "flag-bad"
        if _any_term(low, watch):
            return "flag-watch"
        return ""

    rendered = []
    for part in report.parts:
        safe = html.escape(part)
        css = klass(part)
        if css:
            rendered.append(f'<span class="{css}">{safe}</span>')
        else:
            rendered.append(safe)
    return ", ".join(rendered)


def _any_term(text: str, terms: list[str]) -> bool:
    for term in terms:
        if not term:
            continue
        if len(term) <= 5:
            if re.search(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", text):
                return True
        elif term in text:
            return True
    return False
