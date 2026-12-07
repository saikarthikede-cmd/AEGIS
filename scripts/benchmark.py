"""Local performance measurement for the AEGIS backend pipeline.

This is a *local* benchmark, not a marketing number. It builds an isolated
application (temporary data directory, no provider, egress disabled) and times the
core operations the desktop app performs.

Embedding note: a deterministic stub embedder is used so the measurement isolates
AEGIS's own overhead (validation, AES-GCM storage, chunking, retrieval plumbing,
sanitization). Real FastEmbed inference cost depends on the host CPU and whether the
model is provisioned; the script reports model availability separately rather than
folding it into these numbers.

Run:
    .\\.venv\\Scripts\\python.exe scripts\\benchmark.py
"""

from __future__ import annotations

import hashlib
import json
import math
import statistics
import tempfile
import time
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.local_intelligence.model_provisioning import verify_model_snapshot
from app.local_intelligence.service import build_workspace_index
from app.main import create_app

DIMENSION = 384
DOCUMENT_BODY = (
    ("# Platform Overview\n\n"
     "The platform ingests documents locally and derives a sanitized context package.\n"
     "Contact the on-call owner at owner@example.com; access key AKIAIOSFODNN7EXAMPLE.\n"
     "It uses a queue-backed autoscaler with short-lived worker certificates.\n\n")
    + "\n".join(
        f"## Section {i}\nService {i} handles shard {i} and emits metrics every minute."
        for i in range(40)
    )
).encode("utf-8")

ITERATIONS = 5


class StubEmbedder:
    model_name = "benchmark-stub"
    dimension = DIMENSION

    def _embed(self, text: str) -> list[float]:
        vector = [0.0] * self.dimension
        for word in text.lower().split():
            idx = int.from_bytes(hashlib.sha256(word.encode()).digest()[:4], "big") % self.dimension
            vector[idx] += 1.0
        norm = math.sqrt(sum(x * x for x in vector))
        return [x / norm for x in vector] if norm else vector

    def embed_passages(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)

    def count_tokens(self, text: str) -> int:
        return max(1, len(text.split()))


def _time(operation, iterations: int = ITERATIONS) -> dict[str, float]:
    samples: list[float] = []
    for _ in range(iterations):
        started = time.perf_counter()
        operation()
        samples.append((time.perf_counter() - started) * 1000.0)
    return {
        "min_ms": round(min(samples), 2),
        "median_ms": round(statistics.median(samples), 2),
        "max_ms": round(max(samples), 2),
    }


def run() -> dict[str, object]:
    results: dict[str, object] = {}
    with tempfile.TemporaryDirectory(prefix="aegis-bench-") as tmp:
        settings = Settings(
            environment="test",
            dev_mode=False,
            data_dir=Path(tmp) / "data",
            operating_mode="controlled_external",
            log_level="ERROR",
            _env_file=None,
        )
        app = create_app(settings)
        with TestClient(app) as client:
            client.headers.update({"X-AEGIS-Token": app.state.api_token})

            created: list[str] = []
            counters = {"upload": 0}

            def make_workspace() -> None:
                response = client.post(
                    "/api/v1/workspaces",
                    json={"name": f"bench-{len(created)}", "classification": "internal",
                          "mode": "controlled_external"},
                )
                created.append(response.json()["id"])

            results["workspace_create"] = _time(make_workspace)
            workspace_id = created[-1]

            def upload() -> None:
                counters["upload"] += 1
                body = DOCUMENT_BODY + f"\nunique upload {counters['upload']}\n".encode()
                client.post(
                    f"/api/v1/workspaces/{workspace_id}/documents",
                    files={"file": ("bench.txt", body, "text/plain")},
                )

            results["document_upload"] = _time(upload)

            def parse_once() -> None:
                counters["upload"] += 1
                body = DOCUMENT_BODY + f"\nparse {counters['upload']}\n".encode()
                created_doc = client.post(
                    f"/api/v1/workspaces/{workspace_id}/documents",
                    files={"file": ("parse.txt", body, "text/plain")},
                ).json()
                client.post(
                    f"/api/v1/workspaces/{workspace_id}/documents/{created_doc['id']}/parse"
                )

            results["document_parse"] = _time(parse_once)

            doc = client.post(
                f"/api/v1/workspaces/{workspace_id}/documents",
                files={"file": ("sanitize.txt", DOCUMENT_BODY, "text/plain")},
            ).json()
            client.post(
                f"/api/v1/workspaces/{workspace_id}/documents/{doc['id']}/parse"
            )

            results["privacy_sanitize"] = _time(
                lambda: client.post(
                    f"/api/v1/workspaces/{workspace_id}/documents/{doc['id']}/privacy/sanitize"
                )
            )

            session = app.state.db.session_factory()
            results["index_build_stub"] = _time(
                lambda: build_workspace_index(
                    session, workspace_id, blobs=app.state.blobs, embedder=StubEmbedder()
                ),
                iterations=3,
            )
            session.close()

            results["semantic_search_stub"] = _time(
                lambda: client.post(
                    f"/api/v1/workspaces/{workspace_id}/intelligence/search",
                    json={"query": "queue autoscaler", "limit": 8},
                ),
                iterations=10,
            )

    # Report model availability without timing inference.
    model_dir = Settings(_env_file=None).effective_embedding_cache
    try:
        verify_model_snapshot(model_dir)
        results["embedding_model"] = {"provisioned": True, "path": str(model_dir)}
    except ValueError:
        results["embedding_model"] = {"provisioned": False, "path": str(model_dir)}

    results["parameters"] = {
        "document_bytes": len(DOCUMENT_BODY),
        "iterations": ITERATIONS,
        "stub_dimension": DIMENSION,
    }
    return results


def main() -> None:
    results = run()
    print(json.dumps(results, indent=2))
    print()
    print("Operation                       median(ms)  min(ms)  max(ms)")
    print("-" * 62)
    for name, value in results.items():
        if isinstance(value, dict) and "median_ms" in value:
            print(
                f"{name:30} {value['median_ms']:>10} {value['min_ms']:>8} {value['max_ms']:>8}"
            )
    model = results.get("embedding_model", {})
    if isinstance(model, dict) and not model.get("provisioned"):
        print()
        print("Embedding model not provisioned: real inference/search timing not measured.")


if __name__ == "__main__":
    main()
