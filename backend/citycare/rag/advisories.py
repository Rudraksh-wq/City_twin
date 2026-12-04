"""Advisory retrieval: local embeddings and a FAISS inner-product index.

The default embedder hashes words and character trigrams, so it needs no download and behaves the
same offline and in tests. Any object with the same `embed` method (for example a sentence
transformer) can replace it.
"""

import re
import zlib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Protocol

import faiss
import numpy as np
import yaml

from citycare.config import ROOT

ADVISORY_DIR = ROOT / "data" / "advisories"
STOPWORDS = frozenset(
    [
        "a",
        "an",
        "and",
        "any",
        "are",
        "as",
        "at",
        "be",
        "before",
        "by",
        "can",
        "do",
        "for",
        "from",
        "has",
        "if",
        "in",
        "into",
        "is",
        "it",
        "its",
        "not",
        "of",
        "on",
        "or",
        "so",
        "that",
        "the",
        "their",
        "them",
        "then",
        "to",
        "when",
        "with",
        "was",
        "were",
        "written",
        "demo",
        "sample",
        "issued",
    ]
)


@dataclass(frozen=True)
class Advisory:
    id: str
    title: str
    label: str
    area: str
    text: str


@dataclass(frozen=True)
class Match:
    advisory: Advisory
    score: float


class Embedder(Protocol):
    def embed(self, texts: list[str]) -> np.ndarray: ...


class HashingEmbedder:
    def __init__(self, size: int = 2048) -> None:
        self.size = size

    def _tokens(self, text: str) -> list[str]:
        words = [
            w for w in re.findall(r"[a-z0-9\u0c80-\u0cff]+", text.lower()) if w not in STOPWORDS
        ]
        grams = [f"#{w[i : i + 3]}" for w in words for i in range(len(w) - 2)]
        return words * 3 + grams

    def embed(self, texts: list[str]) -> np.ndarray:
        table = np.zeros((len(texts), self.size), dtype=np.float32)
        for row, text in enumerate(texts):
            for token in self._tokens(text):
                table[row, zlib.crc32(token.encode()) % self.size] += 1.0
        table = np.log1p(table)
        norms = np.linalg.norm(table, axis=1, keepdims=True)
        return table / np.where(norms == 0, 1, norms)


def load_advisories(directory: Path = ADVISORY_DIR) -> list[Advisory]:
    advisories = []
    for path in sorted(directory.glob("*.md")):
        _, header, body = path.read_text(encoding="utf-8").split("---", 2)
        meta = yaml.safe_load(header)
        advisories.append(
            Advisory(path.stem, meta["title"], meta["label"], meta["area"], body.strip())
        )
    return advisories


class AdvisoryIndex:
    def __init__(self, advisories: list[Advisory], embedder: Embedder | None = None) -> None:
        if not advisories:
            raise ValueError("no advisories to index")
        self.advisories = advisories
        self.embedder = embedder or HashingEmbedder()
        vectors = self.embedder.embed([f"{a.title}. {a.area}. {a.text}" for a in advisories])
        self.index = faiss.IndexFlatIP(vectors.shape[1])
        self.index.add(vectors)

    def search(self, query: str, limit: int = 3, minimum: float = 0.05) -> list[Match]:
        scores, rows = self.index.search(self.embedder.embed([query]), limit)
        return [
            Match(self.advisories[row], round(float(score), 4))
            for score, row in zip(scores[0], rows[0], strict=True)
            if row >= 0 and score >= minimum
        ]


@lru_cache(maxsize=1)
def default_index() -> AdvisoryIndex:
    return AdvisoryIndex(load_advisories())
