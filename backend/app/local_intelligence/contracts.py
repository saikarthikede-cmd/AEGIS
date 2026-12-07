"""Local intelligence protocols and result types."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class SearchHit:
    workspace_id: str
    document_id: str
    chunk_id: str
    score: float
    text: str
    char_start: int
    char_end: int
    page_start: int | None
    page_end: int | None
    heading_path: tuple[str, ...]
    original_filename: str


class EmbeddingProvider(Protocol):
    """Creates normalized dense vectors; methods must not perform implicit downloads."""

    model_name: str
    dimension: int

    def embed_passages(self, texts: list[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...

    def count_tokens(self, text: str) -> int: ...


class VectorIndex(Protocol):
    """Stores/searches vectors for one workspace, with integer row IDs."""

    @property
    def dimension(self) -> int: ...

    def add(self, row_ids: list[int], vectors: list[list[float]]) -> None: ...

    def search(self, vector: list[float], limit: int) -> list[tuple[int, float]]: ...

    def serialize(self) -> bytes: ...


class ModelUnavailableError(RuntimeError):
    """Raised when a requested local model is not cached (never auto-download)."""


class IndexIntegrityError(RuntimeError):
    """Raised when an encrypted index's metadata or vector file is inconsistent."""
