from __future__ import annotations

import hashlib
import math
from collections.abc import Sequence
from typing import Protocol


class EmbeddingProvider(Protocol):
    model_name: str

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        ...

    def embed_query(self, text: str) -> list[float]:
        ...


class HashingEmbeddingProvider:
    """Deterministic local embedding provider for tests and offline smoke runs."""

    def __init__(self, dimension: int = 384, model_name: str = "hashing-local-384"):
        self.dimension = dimension
        self.model_name = model_name

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._embed_one(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed_one(text)

    def _embed_one(self, text: str) -> list[float]:
        vector = [0.0] * self.dimension
        for token in text.lower().split():
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            index = int.from_bytes(digest[:4], "big") % self.dimension
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vector[index] += sign
        norm = math.sqrt(sum(value * value for value in vector))
        if norm == 0:
            return vector
        return [value / norm for value in vector]


class SentenceTransformerEmbeddingProvider:
    def __init__(self, model_name: str):
        self.model_name = model_name
        self._model = None

    @property
    def model(self):
        if self._model is None:
            try:
                from sentence_transformers import SentenceTransformer
            except ImportError as exc:
                raise RuntimeError(
                    "sentence-transformers is not installed. Run `pip install -r requirements.txt`."
                ) from exc
            self._model = SentenceTransformer(self.model_name)
        return self._model

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        prepared = [self._prepare_passage(text) for text in texts]
        embeddings = self.model.encode(prepared, normalize_embeddings=True)
        return [embedding.tolist() for embedding in embeddings]

    def embed_query(self, text: str) -> list[float]:
        prepared = f"query: {text}" if "e5" in self.model_name.lower() else text
        embedding = self.model.encode([prepared], normalize_embeddings=True)[0]
        return embedding.tolist()

    def _prepare_passage(self, text: str) -> str:
        if "e5" in self.model_name.lower():
            return f"passage: {text}"
        return text


def create_embedding_provider(provider: str, model_name: str) -> EmbeddingProvider:
    normalized = provider.lower()
    if normalized in {"hash", "hashing", "fake"}:
        return HashingEmbeddingProvider(model_name=model_name or "hashing-local-384")
    if normalized in {"sentence-transformers", "sentence_transformers", "local"}:
        return SentenceTransformerEmbeddingProvider(model_name)
    raise ValueError(f"Unsupported embedding provider: {provider}")
