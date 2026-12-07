"""FAISS CPU index implementation for normalized cosine similarity."""

from __future__ import annotations

import faiss
import numpy as np

from app.local_intelligence.contracts import IndexIntegrityError


class FaissVectorIndex:
    """FAISS inner-product index; normalized vectors make scores cosine-like."""

    def __init__(self, dimension: int, index: faiss.IndexIDMap2 | None = None) -> None:
        if dimension <= 0:
            raise ValueError("dimension_must_be_positive")
        self._dimension = dimension
        self._index = index or faiss.IndexIDMap2(faiss.IndexFlatIP(dimension))
        if self._index.d != dimension:
            raise IndexIntegrityError("faiss_dimension_mismatch")

    @property
    def dimension(self) -> int:
        return self._dimension

    @property
    def count(self) -> int:
        return int(self._index.ntotal)

    def add(self, row_ids: list[int], vectors: list[list[float]]) -> None:
        if len(row_ids) != len(vectors):
            raise ValueError("row_id_vector_count_mismatch")
        if not row_ids:
            return
        if len(set(row_ids)) != len(row_ids):
            raise ValueError("duplicate_row_id")
        matrix = _matrix(vectors, self._dimension)
        if np.any(np.linalg.norm(matrix, axis=1) < 0.999) or np.any(
            np.linalg.norm(matrix, axis=1) > 1.001
        ):
            raise ValueError("vectors_must_be_l2_normalized")
        ids = np.asarray(row_ids, dtype=np.int64)
        self._index.add_with_ids(matrix, ids)

    def search(self, vector: list[float], limit: int) -> list[tuple[int, float]]:
        if limit <= 0 or self.count == 0:
            return []
        query = _matrix([vector], self._dimension)
        if not np.isclose(float(np.linalg.norm(query[0])), 1.0, atol=1e-3):
            raise ValueError("query_vector_must_be_l2_normalized")
        scores, ids = self._index.search(query, min(limit, self.count))
        return [
            (int(row_id), float(score))
            for row_id, score in zip(ids[0], scores[0], strict=True)
            if row_id >= 0 and np.isfinite(score)
        ]

    def serialize(self) -> bytes:
        return faiss.serialize_index(self._index).tobytes()

    @classmethod
    def deserialize(cls, payload: bytes, *, expected_dimension: int) -> FaissVectorIndex:
        try:
            index = faiss.deserialize_index(np.frombuffer(payload, dtype=np.uint8).copy())
        except Exception as exc:
            raise IndexIntegrityError("faiss_index_corrupt") from exc
        if index.d != expected_dimension or not isinstance(index, faiss.IndexIDMap2):
            raise IndexIntegrityError("faiss_index_incompatible")
        return cls(expected_dimension, index)


def _matrix(vectors: list[list[float]], dimension: int) -> np.ndarray:
    try:
        matrix = np.asarray(vectors, dtype=np.float32)
    except (TypeError, ValueError) as exc:
        raise ValueError("invalid_vector_values") from exc
    if matrix.ndim != 2 or matrix.shape[1] != dimension:
        raise ValueError("vector_dimension_mismatch")
    if not np.isfinite(matrix).all():
        raise ValueError("non_finite_vector")
    return np.ascontiguousarray(matrix)
