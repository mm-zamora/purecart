"""Keyword plus FAISS search over the scored catalog.

Embeddings are cached under .cache so the next launch skips the slow step.
The OpenMP workaround is applied when the package is imported.
"""

import hashlib
import re

import numpy as np

from purecart.config import EMBEDDING_MODEL, STORE_ALIASES, STORE_BRANDS
from purecart.paths import CACHE_DIR

_STOP = {
    "the",
    "and",
    "with",
    "for",
    "from",
    "that",
    "this",
    "about",
    "into",
    "your",
    "have",
    "want",
}


def tokens(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9']+", (text or "").lower())
    return [word for word in words if len(word) > 2 and word not in _STOP]


def mentioned_store(text: str) -> str | None:
    low = (text or "").lower()
    for store, aliases in STORE_ALIASES.items():
        for alias in aliases:
            if re.search(rf"\b{re.escape(alias)}\b", low):
                return store
    return None


def house_brand(brand: str, store: str | None) -> bool:
    if not store:
        return False
    low = (brand or "").lower()
    return any(name in low for name in STORE_BRANDS.get(store, []))


class HashEmbedder:
    """Tiny stand-in for tests. Same interface as the local model."""

    def __init__(self, dim: int = 32):
        self.dim = dim

    def embed(self, texts: list[str]) -> np.ndarray:
        rows = np.zeros((len(texts), self.dim), dtype="float32")
        for i, text in enumerate(texts):
            for token in tokens(text) or ["empty"]:
                # hashlib, not hash(): the builtin is salted per process.
                bucket = int.from_bytes(hashlib.md5(token.encode()).digest()[:2], "little")
                rows[i, bucket % self.dim] += 1.0
        norms = np.linalg.norm(rows, axis=1, keepdims=True)
        norms[norms == 0] = 1
        return rows / norms


class FastEmbedder:
    """all-MiniLM-L6-v2 through ONNX, so the app does not need PyTorch."""

    def __init__(self, cache_dir):
        from fastembed import TextEmbedding

        self.model = TextEmbedding(model_name=EMBEDDING_MODEL, cache_dir=str(cache_dir))
        self.dim = 384

    def embed(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype="float32")
        rows = [np.asarray(vector, dtype="float32") for vector in self.model.embed(texts)]
        matrix = np.vstack(rows)
        norms = np.linalg.norm(matrix, axis=1, keepdims=True)
        norms[norms == 0] = 1
        return (matrix / norms).astype("float32")


class ProductIndex:
    def __init__(self, catalog, embedder=None, cache_dir=None):
        self.catalog = catalog
        self.embedder = embedder
        self.cache_dir = cache_dir or (CACHE_DIR / "embeddings")
        self._index = None
        self.semantic = False
        self.build_note = ""

    def build(self) -> None:
        if self.embedder is None:
            try:
                self.embedder = FastEmbedder(CACHE_DIR / "fastembed")
            except Exception as exc:
                self.semantic = False
                self.build_note = f"Name search only ({exc.__class__.__name__})."
                return
        try:
            vectors = self._vectors()
        except Exception as exc:
            self.semantic = False
            self.build_note = f"Name search only ({exc.__class__.__name__})."
            return
        import faiss

        index = faiss.IndexFlatIP(vectors.shape[1])
        index.add(vectors)
        self._index = index
        self.semantic = True
        self.build_note = "Semantic index ready."

    def _cache_path(self):
        digest = hashlib.sha1()
        digest.update(EMBEDDING_MODEL.encode())
        digest.update(type(self.embedder).__name__.encode())
        digest.update(str(getattr(self.embedder, "dim", "")).encode())
        for product in self.catalog.products:
            digest.update(b"\n")
            digest.update(product.code.encode())
            digest.update(product.name.encode())
        return self.cache_dir / f"products-{digest.hexdigest()[:16]}.npy"

    def _document(self, product) -> str:
        ingredients = product.ingredients[:240]
        return f"{product.name}. {product.brand}. {product.category}. {ingredients}"

    def _vectors(self) -> np.ndarray:
        path = self._cache_path()
        if path.exists():
            return np.load(path).astype("float32")
        texts = [self._document(product) for product in self.catalog.products]
        vectors = self.embedder.embed(texts).astype("float32")
        path.parent.mkdir(parents=True, exist_ok=True)
        np.save(path, vectors)
        return vectors

    def _keyword(self, product, query: str, query_tokens: list[str]) -> float:
        if not query_tokens:
            return 0.0
        blob = f"{product.name} {product.brand} {product.category}".lower()
        covered = sum(token in blob for token in query_tokens) / len(query_tokens)
        score = float(covered)
        if query.lower().strip() and query.lower().strip() in product.name.lower():
            score += 0.45
        elif any(token in product.brand.lower() for token in query_tokens) and covered >= 0.5:
            score += 0.2
        return score

    def search(self, query: str, limit: int = 8, certified_only: bool = False, store: str | None = None, category: str | None = None):
        query_tokens = tokens(query)
        size = len(self.catalog.products)
        if size == 0:
            return []
        blended = np.zeros(size, dtype="float32")
        for i, product in enumerate(self.catalog.products):
            blended[i] = self._keyword(product, query, query_tokens)

        if self.semantic and self._index is not None and self.embedder is not None:
            query_vector = self.embedder.embed([query]).astype("float32")
            k = min(60, self._index.ntotal)
            sims, ids = self._index.search(query_vector, k)
            semantic = np.zeros(size, dtype="float32")
            for sim, idx in zip(sims[0], ids[0]):
                if idx >= 0:
                    semantic[idx] = max(float(sim), 0.0)
            blended = 0.55 * semantic + 0.45 * np.minimum(blended, 1.0)

        if store:
            store_low = store.lower()
            for i, product in enumerate(self.catalog.products):
                if house_brand(product.brand, store) or store_low in product.stores.lower():
                    blended[i] += 0.1
        for i, product in enumerate(self.catalog.products):
            if not product.reliable:
                blended[i] -= 0.25

        order = np.argsort(-blended)
        hits = []
        for idx in order:
            product = self.catalog.products[int(idx)]
            if certified_only and not product.score.certified:
                continue
            if category and product.category != category:
                continue
            # Ignore rows the query does not touch at all when we have no semantic index.
            if not self.semantic and query_tokens:
                blob = f"{product.name} {product.brand} {product.category}".lower()
                if not any(token in blob for token in query_tokens):
                    continue
            if self.semantic and blended[idx] < 0.05 and query_tokens:
                blob = f"{product.name} {product.brand} {product.category}".lower()
                if not any(token in blob for token in query_tokens):
                    continue
            hits.append(product)
            if len(hits) >= limit:
                break
        return hits

    def search_public(self, query: str, limit: int = 6, certified_only: bool = False, store: str | None = None) -> list[dict]:
        try:
            limit = int(limit)
        except (TypeError, ValueError):
            limit = 6
        limit = max(1, min(limit, 8))
        if isinstance(store, str):
            store = mentioned_store(store) or store
        hits = self.search(query, limit=limit, certified_only=bool(certified_only), store=store)
        return [brief_product(product) for product in hits]

    def alternatives(self, product, limit: int = 3):
        """Cleaner products in the same category, one per brand."""
        pool = self.search(f"{product.name} {product.category}", limit=30, category=product.category)
        cleaner = [
            hit
            for hit in pool
            if hit.code != product.code
            and hit.reliable
            and hit.score.total >= product.score.total + 5
        ]
        certified = [hit for hit in cleaner if hit.score.certified]
        chosen = certified or cleaner
        results = []
        seen = {product.brand.lower()}
        for hit in chosen:
            if hit.brand.lower() in seen:
                continue
            seen.add(hit.brand.lower())
            results.append(hit)
            if len(results) >= limit:
                break
        return results

    def is_ambiguous(self, query: str, hits=None) -> bool:
        """Several brands match, and the query didn't name one of them."""
        query_tokens = tokens(query)
        if not query_tokens:
            return False
        hits = list(hits if hits is not None else self.search(query, limit=8))
        strong = []
        for hit in hits:
            blob = f"{hit.name} {hit.brand} {hit.category}".lower()
            if all(token in blob for token in query_tokens):
                strong.append(hit)
        brands = {hit.brand.lower() for hit in strong}
        if len(strong) < 2 or len(brands) < 2:
            return False
        # Words that show up on most of these products are the food, not a brand.
        shared = {}
        for hit in strong:
            for token in set(tokens(f"{hit.name} {hit.category}")):
                shared[token] = shared.get(token, 0) + 1
        common = {token for token, count in shared.items() if count >= 2}
        for token in query_tokens:
            if token in common:
                continue
            owners = {hit.brand.lower() for hit in strong if token in tokens(hit.brand)}
            if len(owners) == 1:
                return False
        return True


def brief_product(product) -> dict:
    score = product.score
    return {
        "code": product.code,
        "name": product.name,
        "brand": product.brand,
        "category": product.category,
        "group": product.group,
        "item_type": product.item_type,
        "quantity": product.quantity,
        "ingredients": product.ingredients[:400],
        "nova": product.nova,
        "sugars_100g": product.sugars_100g,
        "added_sugars_100g": product.added_sugars_100g,
        "score": score.total,
        "certified": score.certified,
        "color": score.color,
        "disqualifiers": list(score.disqualifiers),
        "reliable": product.reliable,
        "source": "open_food_facts",
    }
