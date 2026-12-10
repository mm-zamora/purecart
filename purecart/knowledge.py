"""Chunk the markdown notes and retrieve the ones that fit a question."""

import re
from dataclasses import dataclass

from purecart.paths import KNOWLEDGE_DIR
from purecart.retrieval import tokens


@dataclass
class Chunk:
    title: str
    text: str
    source: str


def chunk_markdown(text: str, source: str, size: int = 700) -> list[Chunk]:
    """Split a note on headings, then pack paragraphs into short chunks.

    A leading "> RAG source:" line is a label for people reading the file.
    It is not part of any chunk.
    """
    text = _without_rag_label(text)
    sections = re.split(r"\n(?=## )", text.strip())
    chunks = []
    for section in sections:
        lines = [line for line in section.strip().splitlines()]
        if not lines:
            continue
        if lines[0].startswith("#"):
            title = lines[0].lstrip("#").strip()
            body = "\n".join(lines[1:]).strip()
        else:
            title = source
            body = section.strip()
        if not body:
            continue
        for piece in _pack(body, size):
            chunks.append(Chunk(title=title, text=piece, source=source))
    return chunks


def _without_rag_label(text: str) -> str:
    kept = [
        line
        for line in text.splitlines()
        if not line.strip().lower().startswith("> rag source:")
    ]
    return "\n".join(kept)


def _pack(body: str, size: int) -> list[str]:
    paragraphs = [part.strip() for part in re.split(r"\n\s*\n", body) if part.strip()]
    if not paragraphs:
        return []
    packed, current = [], ""
    for paragraph in paragraphs:
        if current and len(current) + len(paragraph) + 2 > size:
            packed.append(current)
            current = paragraph
        else:
            current = f"{current}\n\n{paragraph}".strip()
    if current:
        packed.append(current)
    return packed


class KnowledgeBase:
    def __init__(self, embedder=None, directory=None):
        self.embedder = embedder
        self.directory = directory or KNOWLEDGE_DIR
        self.chunks: list[Chunk] = []
        self._index = None

    def build(self) -> None:
        self.chunks = []
        if not self.directory.exists():
            return
        for path in sorted(self.directory.glob("*.md")):
            # README.md explains the index. It is not one of the notes.
            if path.name.lower() == "readme.md":
                continue
            text = path.read_text(encoding="utf-8")
            self.chunks.extend(chunk_markdown(text, path.name))
        if not self.chunks or self.embedder is None:
            return
        try:
            import faiss

            matrix = self.embedder.embed(
                [f"{chunk.title}. {chunk.text}" for chunk in self.chunks]
            ).astype("float32")
            index = faiss.IndexFlatIP(matrix.shape[1])
            index.add(matrix)
            self._index = index
        except Exception:
            self._index = None

    def lookup(self, names, k: int = 3) -> list[dict]:
        queries = [str(name).strip() for name in names if str(name).strip()]
        if not queries or not self.chunks:
            return []
        k = max(1, min(int(k), len(self.chunks)))
        if self._index is not None and self.embedder is not None:
            vector = self.embedder.embed(["; ".join(queries)]).astype("float32")
            sims, ids = self._index.search(vector, k)
            found = []
            for sim, idx in zip(sims[0], ids[0]):
                if idx < 0 or float(sim) <= 0:
                    continue
                found.append(self._public(self.chunks[int(idx)]))
            if found:
                return found
        return self._keyword(queries, k)

    def _keyword(self, queries, k: int) -> list[dict]:
        needles = tokens(" ".join(queries))
        if not needles:
            return []
        scored = []
        for chunk in self.chunks:
            haystack = f"{chunk.title} {chunk.text}".lower()
            score = sum(needle in haystack for needle in needles)
            if score:
                scored.append((score, chunk))
        scored.sort(key=lambda item: (-item[0], item[1].title))
        return [self._public(chunk) for _, chunk in scored[:k]]

    @staticmethod
    def _public(chunk: Chunk) -> dict:
        return {"title": chunk.title, "text": chunk.text, "source": chunk.source}
