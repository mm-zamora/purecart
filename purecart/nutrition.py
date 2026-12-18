"""Nutrition facts from Open Food Facts, with a sanity check before we trust them.

Per-serving numbers are preferred. Per 100 g is used when a serving was not
published. Sodium in the API is grams; we store milligrams.
"""

import json
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from purecart.paths import CACHE_DIR, DATA_DIR

USER_AGENT = "PureCart/1.0 (class project; nutrition lookup)"
OFF_PRODUCT = "https://world.openfoodfacts.org/api/v2/product/{code}.json"
OFF_SEARCH = "https://world.openfoodfacts.org/api/v2/search"
OFF_PAGE = "https://world.openfoodfacts.org/product/{code}"
FIELDS = "code,product_name,brands,ingredients_text,nutriments,serving_size"
NUTRITION_FILE = DATA_DIR / "nutrition.json"
REQUEST_TIMEOUT = 8

# Restaurant sites we are willing to call "published by" that chain.
CHAINS = (
    ("mcdonald", "McDonald's", ("mcdonalds.com",)),
    ("chipotle", "Chipotle", ("chipotle.com",)),
    ("chick-fil-a", "Chick-fil-A", ("chick-fil-a.com", "cfacdn.com")),
    ("chickfil", "Chick-fil-A", ("chick-fil-a.com",)),
    ("starbucks", "Starbucks", ("starbucks.com",)),
    ("wendy", "Wendy's", ("wendys.com",)),
    ("taco bell", "Taco Bell", ("tacobell.com",)),
    ("subway", "Subway", ("subway.com",)),
    ("panera", "Panera", ("panerabread.com",)),
    ("burger king", "Burger King", ("bk.com", "burgerking.com")),
    ("dunkin", "Dunkin'", ("dunkindonuts.com", "dunkin.com")),
)


@dataclass
class NutritionFacts:
    serving: str
    calories: float | None
    protein_g: float | None
    carbs_g: float | None
    fat_g: float | None
    fiber_g: float | None
    sugar_g: float | None
    sodium_mg: float | None
    source: str  # open_food_facts, published, web, estimate
    source_label: str
    source_url: str = ""
    basis: str = "serving"  # serving or 100g

    def as_dict(self) -> dict:
        return {
            "serving": self.serving,
            "calories": self.calories,
            "protein_g": self.protein_g,
            "carbs_g": self.carbs_g,
            "fat_g": self.fat_g,
            "fiber_g": self.fiber_g,
            "sugar_g": self.sugar_g,
            "sodium_mg": self.sodium_mg,
            "source": self.source,
            "source_label": self.source_label,
            "source_url": self.source_url,
            "basis": self.basis,
        }


def check_macros(calories, protein, carbs, fat, fiber=None, sugar=None, sodium=None, *, per_100g=False) -> str:
    """'ok', 'inconsistent', or 'invalid'.

    Invalid numbers are dropped. Inconsistent ones can still be shown, but
    only with an Estimate label, never as a cited source.
    """
    values = [calories, protein, carbs, fat, fiber, sugar, sodium]
    if any(value is not None and value < 0 for value in values):
        return "invalid"
    if calories is not None and calories > (950 if per_100g else 2500):
        return "invalid"
    for value, cap in ((protein, 120 if per_100g else 220), (carbs, 120 if per_100g else 400), (fat, 100 if per_100g else 250)):
        if value is not None and value > cap:
            return "invalid"
    if sodium is not None and sodium > (4000 if per_100g else 10000):
        return "invalid"
    if sugar is not None and carbs is not None and sugar > carbs + 2:
        return "inconsistent"
    if None not in (calories, protein, carbs, fat):
        expected = 4 * protein + 4 * carbs + 9 * fat
        if calories <= 15:
            if expected > 45:
                return "inconsistent"
        elif expected / calories < 0.7 or expected / calories > 1.4:
            return "inconsistent"
    return "ok"


def _number(payload: dict, *keys) -> float | None:
    for key in keys:
        if key not in payload or payload[key] in (None, ""):
            continue
        try:
            return float(payload[key])
        except (TypeError, ValueError):
            continue
    return None


def _sodium_mg(payload: dict, *keys) -> float | None:
    for key in keys:
        if key not in payload or payload[key] in (None, ""):
            continue
        try:
            value = float(payload[key])
        except (TypeError, ValueError):
            continue
        unit = str(payload.get(key.replace("_100g", "_unit").replace("_serving", "_unit"), "") or payload.get("sodium_unit") or "g")
        unit = unit.lower()
        if "mg" in unit:
            return value
        # The API publishes sodium in grams. A value under 20 is grams.
        if value < 20:
            return value * 1000
        return value
    return None


def facts_from_nutriments(nutriments: dict, serving_size: str = "", code: str = "") -> NutritionFacts | None:
    """Build facts from an Open Food Facts `nutriments` object, or None if unusable."""
    if not isinstance(nutriments, dict):
        return None
    per_serving = _number(nutriments, "energy-kcal_serving")
    per_100 = _number(nutriments, "energy-kcal_100g", "energy-kcal")
    use_serving = per_serving is not None
    if use_serving:
        calories = per_serving
        protein = _number(nutriments, "proteins_serving")
        carbs = _number(nutriments, "carbohydrates_serving")
        fat = _number(nutriments, "fat_serving")
        fiber = _number(nutriments, "fiber_serving")
        sugar = _number(nutriments, "sugars_serving")
        sodium = _sodium_mg(nutriments, "sodium_serving")
        serving = (serving_size or "1 serving").strip()
        basis = "serving"
        per_100g = False
    else:
        calories = per_100
        protein = _number(nutriments, "proteins_100g", "proteins")
        carbs = _number(nutriments, "carbohydrates_100g", "carbohydrates")
        fat = _number(nutriments, "fat_100g", "fat")
        fiber = _number(nutriments, "fiber_100g", "fiber")
        sugar = _number(nutriments, "sugars_100g", "sugars")
        sodium = _sodium_mg(nutriments, "sodium_100g", "sodium")
        serving = "100 g"
        basis = "100g"
        per_100g = True
    if calories is None and protein is None and fat is None:
        return None
    verdict = check_macros(calories, protein, carbs, fat, fiber, sugar, sodium, per_100g=per_100g)
    if verdict != "ok":
        return None
    url = OFF_PAGE.format(code=code) if code else ""
    return NutritionFacts(
        serving=serving,
        calories=calories,
        protein_g=protein,
        carbs_g=carbs,
        fat_g=fat,
        fiber_g=fiber,
        sugar_g=sugar,
        sodium_mg=sodium,
        source="open_food_facts",
        source_label="Open Food Facts",
        source_url=url,
        basis=basis,
    )


def facts_from_off_payload(payload: dict) -> NutritionFacts | None:
    if not isinstance(payload, dict):
        return None
    if payload.get("status") == 0:
        return None
    product = payload.get("product") if isinstance(payload.get("product"), dict) else payload
    code = str(payload.get("code") or product.get("code") or "")
    return facts_from_nutriments(
        product.get("nutriments") or {},
        serving_size=str(product.get("serving_size") or ""),
        code=code,
    )


def load_nutrition_table(path: Path | None = None) -> dict[str, NutritionFacts]:
    file_path = path or NUTRITION_FILE
    if not file_path.exists():
        return {}
    try:
        raw = json.loads(file_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    table = {}
    for code, row in raw.items():
        if not isinstance(row, dict):
            continue
        verdict = check_macros(
            row.get("calories"),
            row.get("protein_g"),
            row.get("carbs_g"),
            row.get("fat_g"),
            row.get("fiber_g"),
            row.get("sugar_g"),
            row.get("sodium_mg"),
            per_100g=row.get("basis") == "100g",
        )
        if verdict != "ok":
            continue
        table[str(code)] = NutritionFacts(
            serving=str(row.get("serving") or ""),
            calories=row.get("calories"),
            protein_g=row.get("protein_g"),
            carbs_g=row.get("carbs_g"),
            fat_g=row.get("fat_g"),
            fiber_g=row.get("fiber_g"),
            sugar_g=row.get("sugar_g"),
            sodium_mg=row.get("sodium_mg"),
            source="open_food_facts",
            source_label="Open Food Facts",
            source_url=str(row.get("source_url") or OFF_PAGE.format(code=code)),
            basis=str(row.get("basis") or "serving"),
        )
    return table


def chain_match(restaurant: str):
    low = (restaurant or "").lower()
    for key, display, domains in CHAINS:
        if key in low:
            return display, list(domains)
    return None


def _url_key(url: str) -> str:
    parsed = urllib.parse.urlparse(url.split("?")[0])
    return (parsed.netloc.lower() + parsed.path).rstrip("/").lower()


def _source_rank(url: str) -> tuple:
    """Prefer the public English site over a dev host or a Spanish path."""
    parsed = urllib.parse.urlparse(url)
    host = parsed.netloc.lower()
    path = parsed.path.lower()
    score = 0
    if host.startswith("www."):
        score += 4
    if host.startswith(("dev.", "stage.", "staging.")) or ".dev." in host or ".stage." in host:
        score -= 6
    if "/us/en-us/" in path or path.rstrip("/").endswith("/us/en-us"):
        score += 3
    if "/us/es-us/" in path or "/es-us/" in path:
        score -= 3
    return (score, url)


def pick_source_url(cited: list[str], suggested: str = "") -> str:
    """A URL counts only when the search response actually cited it.

    If Grok named a URL and that exact address was cited, use it. Otherwise
    stay on the same site when we can, and prefer www and an English /us/en-us/
    path over dev, stage, or a Spanish page.
    """
    clean = []
    for url in cited:
        if isinstance(url, str) and url.startswith("http"):
            clean.append(url.split("?")[0])
    if not clean:
        return ""
    if suggested.startswith("http"):
        wanted = _url_key(suggested)
        for url in clean:
            if _url_key(url) == wanted:
                return url
        suggested_host = urllib.parse.urlparse(suggested).netloc.lower().removeprefix("www.")
        same_site = []
        for url in clean:
            host = urllib.parse.urlparse(url).netloc.lower().removeprefix("www.")
            if suggested_host and (suggested_host in host or host in suggested_host):
                same_site.append(url)
        if same_site:
            clean = same_site
    return max(clean, key=_source_rank)


def label_external_facts(fields: dict, cited_urls: list[str], restaurant: str) -> NutritionFacts | None:
    """Turn a web-search JSON row into facts. Unsourced or inconsistent rows stay estimates."""
    if not isinstance(fields, dict) or fields.get("found") is False:
        return None
    try:
        calories = float(fields["calories"]) if fields.get("calories") is not None else None
    except (TypeError, ValueError):
        return None
    def num(name):
        if fields.get(name) is None or fields.get(name) == "":
            return None
        try:
            return float(fields[name])
        except (TypeError, ValueError):
            return None

    protein, carbs, fat = num("protein_g"), num("carbs_g"), num("fat_g")
    fiber, sugar, sodium = num("fiber_g"), num("sugar_g"), num("sodium_mg")
    verdict = check_macros(calories, protein, carbs, fat, fiber, sugar, sodium)
    if verdict == "invalid" or calories is None:
        return None
    url = "" if verdict == "inconsistent" else pick_source_url(cited_urls, str(fields.get("source_url") or ""))
    if verdict == "inconsistent" or not url:
        return NutritionFacts(
            serving=str(fields.get("serving") or ""),
            calories=calories,
            protein_g=protein,
            carbs_g=carbs,
            fat_g=fat,
            fiber_g=fiber,
            sugar_g=sugar,
            sodium_mg=sodium,
            source="estimate",
            source_label="Estimate",
            basis="serving",
        )
    matched = chain_match(restaurant)
    host = urllib.parse.urlparse(url).netloc.lower()
    if matched and any(domain in host for domain in matched[1]):
        source, label = "published", f"Published by {matched[0]}"
    else:
        source, label = "web", "Web source"
    return NutritionFacts(
        serving=str(fields.get("serving") or ""),
        calories=calories,
        protein_g=protein,
        carbs_g=carbs,
        fat_g=fat,
        fiber_g=fiber,
        sugar_g=sugar,
        sodium_mg=sodium,
        source=source,
        source_label=label,
        source_url=url,
        basis="serving",
    )


class OffClient:
    """Cached reads of the Open Food Facts product API. `opener` is for tests."""

    def __init__(self, cache_dir: Path | None = None, opener=None, timeout: float = REQUEST_TIMEOUT):
        self.cache_dir = cache_dir or (CACHE_DIR / "off")
        self.opener = opener or _urlopen
        self.timeout = timeout

    def by_code(self, code: str) -> NutritionFacts | None:
        code = str(code or "").strip()
        if not code:
            return None
        cached = self._read_cache(code)
        if cached is not None:
            return facts_from_off_payload(cached) if cached else None
        url = OFF_PRODUCT.format(code=urllib.parse.quote(code)) + "?fields=" + FIELDS
        payload = None
        for _attempt in (1, 2):
            try:
                payload = self.opener(url, self.timeout)
            except (TimeoutError, socket.timeout, urllib.error.URLError):
                payload = None
            if payload is not None:
                break
        if payload is None:
            return None
        self._write_cache(code, payload)
        return facts_from_off_payload(payload)

    def search(self, query: str, limit: int = 3) -> list[dict]:
        """Name search for products that are not in the local extract."""
        query = (query or "").strip()
        if not query:
            return []
        params = urllib.parse.urlencode(
            {"search_terms": query, "page_size": max(1, min(limit, 8)), "fields": FIELDS}
        )
        try:
            payload = self.opener(f"{OFF_SEARCH}?{params}", self.timeout)
        except (TimeoutError, socket.timeout, urllib.error.URLError):
            return []
        if not payload:
            return []
        found = []
        for product in payload.get("products") or []:
            facts = facts_from_nutriments(
                product.get("nutriments") or {},
                serving_size=str(product.get("serving_size") or ""),
                code=str(product.get("code") or ""),
            )
            if facts is None:
                continue
            found.append(
                {
                    "code": str(product.get("code") or ""),
                    "name": product.get("product_name") or "",
                    "brand": product.get("brands") or "",
                    "ingredients": product.get("ingredients_text") or "",
                    "facts": facts,
                }
            )
        return found

    def _path(self, code: str) -> Path:
        safe = re.sub(r"[^A-Za-z0-9]", "", code) or "unknown"
        return self.cache_dir / f"{safe}.json"

    def _read_cache(self, code: str):
        path = self._path(code)
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None

    def _write_cache(self, code: str, payload: dict) -> None:
        path = self._path(code)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload), encoding="utf-8")


def _urlopen(url: str, timeout: float):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return {"status": 0}
        return None
