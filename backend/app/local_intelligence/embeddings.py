"""FastEmbed implementation with explicit, offline-only runtime behaviour."""

from __future__ import annotations

import threading
from pathlib import Path

import numpy as np
from fastembed import TextEmbedding

from app.local_intelligence.contracts import ModelUnavailableError
from app.local_intelligence.model_provisioning import verify_model_snapshot

DEFAULT_MODEL = "BAAI/bge-small-en-v1.5"
DEFAULT_DIMENSION = 384

# Loading the ONNX model and re-hashing its ~130 MB of files costs ~130 ms and
# allocates a fresh session per call. Routes otherwise rebuild it on every
# search/preview. Cache one provider per (cache_dir, model_name), guarded by a
# lock. The model files are hash-verified once per cached instance; if an operator
# re-provisions the model, restarting the backend (or a new cache dir) refreshes
# it, which is the documented provisioning flow.
_EMBEDDER_CACHE: dict[tuple[str, str], FastEmbedProvider] = {}
_EMBEDDER_CACHE_LOCK = threading.Lock()


class FastEmbedProvider:
    """FastEmbed ONNX provider. Inference never downloads missing model files."""

    def __init__(
        self,
        cache_dir: Path,
        *,
        model_name: str = DEFAULT_MODEL,
        threads: int = 2,
    ) -> None:
        self.model_name = model_name
        self.dimension = TextEmbedding.get_embedding_size(model_name)
        try:
            verify_model_snapshot(cache_dir)
            self._model = TextEmbedding(
                model_name=model_name,
                specific_model_path=str(cache_dir),
                threads=threads,
                local_files_only=True,
                providers=["CPUExecutionProvider"],
            )
        except Exception as exc:
            raise ModelUnavailableError("embedding_model_not_cached_or_invalid") from exc

    def embed_passages(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        vectors = [
            np.asarray(vector, dtype=np.float32)
            for vector in self._model.passage_embed(texts)
        ]
        return [_normalize(vector) for vector in vectors]

    def embed_query(self, text: str) -> list[float]:
        vectors = list(self._model.query_embed(text))
        if len(vectors) != 1:
            raise RuntimeError("embedding_provider_invalid_result")
        return _normalize(np.asarray(vectors[0], dtype=np.float32))

    def count_tokens(self, text: str) -> int:
        if not text.strip():
            return 0
        return int(self._model.token_count(text))


def get_cached_embedder(
    cache_dir: Path,
    *,
    model_name: str = DEFAULT_MODEL,
    threads: int = 2,
) -> FastEmbedProvider:
    """Return a process-wide cached provider, building it at most once per key."""
    key = (str(Path(cache_dir).expanduser().resolve()), model_name)
    cached = _EMBEDDER_CACHE.get(key)
    if cached is not None:
        return cached
    with _EMBEDDER_CACHE_LOCK:
        cached = _EMBEDDER_CACHE.get(key)
        if cached is None:
            cached = FastEmbedProvider(cache_dir, model_name=model_name, threads=threads)
            _EMBEDDER_CACHE[key] = cached
        return cached


def _normalize(vector: np.ndarray) -> list[float]:
    if vector.ndim != 1 or not np.isfinite(vector).all():
        raise RuntimeError("embedding_provider_invalid_vector")
    norm = float(np.linalg.norm(vector))
    if norm == 0.0:
        raise RuntimeError("embedding_provider_zero_vector")
    normalized = vector / norm
    return normalized.astype(np.float32, copy=False).tolist()
