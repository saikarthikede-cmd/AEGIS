"""Unit tests for FAISS vector-index invariants."""

from __future__ import annotations

import math

import pytest

from app.local_intelligence.contracts import IndexIntegrityError
from app.local_intelligence.vector_index import FaissVectorIndex


def _unit(x: float, y: float) -> list[float]:
    norm = math.sqrt(x * x + y * y)
    return [x / norm, y / norm]


def test_cosine_search_ranking_and_roundtrip() -> None:
    index = FaissVectorIndex(2)
    index.add([9, 4, 7], [_unit(1, 0), _unit(0, 1), _unit(0.8, 0.2)])
    assert index.search(_unit(1, 0), 2)[0][0] == 9

    loaded = FaissVectorIndex.deserialize(index.serialize(), expected_dimension=2)
    assert loaded.count == 3
    assert loaded.search(_unit(1, 0), 2) == index.search(_unit(1, 0), 2)


def test_index_rejects_bad_dimensions_and_nonfinite_values() -> None:
    index = FaissVectorIndex(2)
    with pytest.raises(ValueError, match="vector_dimension_mismatch"):
        index.add([1], [[1.0]])
    with pytest.raises(ValueError, match="non_finite_vector"):
        index.add([1], [[float("nan"), 0.0]])


def test_index_rejects_non_normalized_vectors() -> None:
    index = FaissVectorIndex(2)
    with pytest.raises(ValueError, match="vectors_must_be_l2_normalized"):
        index.add([1], [[1.0, 1.0]])


def test_index_rejects_duplicate_ids() -> None:
    index = FaissVectorIndex(2)
    with pytest.raises(ValueError, match="duplicate_row_id"):
        index.add([3, 3], [_unit(1, 0), _unit(0, 1)])


def test_deserialize_rejects_corrupt_and_wrong_dimension() -> None:
    with pytest.raises(IndexIntegrityError):
        FaissVectorIndex.deserialize(b"not index", expected_dimension=2)
    index = FaissVectorIndex(2)
    with pytest.raises(IndexIntegrityError):
        FaissVectorIndex.deserialize(index.serialize(), expected_dimension=3)
