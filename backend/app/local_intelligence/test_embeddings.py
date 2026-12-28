"""Deterministic embeddings for integration tests; no model files or network."""

from __future__ import annotations

import hashlib
import math


class DeterministicTestEmbedder:
    """Small word-hash embedder used only when AEGIS_MOCK_EMBEDDINGS is set."""

    model_name = "test-hash-embedder-v1"
    dimension = 32

    def _embed(self, text: str) -> list[float]:
        vector = [0.0] * self.dimension
        for token in text.lower().split():
            slot = (
                int.from_bytes(hashlib.sha256(token.encode()).digest()[:4], "big")
                % self.dimension
            )
            vector[slot] += 1.0
        norm = math.sqrt(sum(value * value for value in vector))
        return [value / norm for value in vector] if norm else vector

    def embed_passages(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)

    def count_tokens(self, text: str) -> int:
        return max(1, len(text.split()))
