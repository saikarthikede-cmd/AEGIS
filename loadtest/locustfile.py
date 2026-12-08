"""Locust load profile for the AEGIS local API.

This models a *bounded, local* desktop workload (this app runs on one machine and
binds loopback), not an internet-scale service: it proves the backend holds under
sustained concurrency without unbounded growth, 5xx responses, or deadlock on the
single-writer SQLite path. It is invoked by ``scripts/loadtest.ps1`` against an
isolated backend with a fixed token; it never enables egress.

Run directly:

    locust -f loadtest/locustfile.py --headless -u 10 -r 2 -t 30s \
        --host http://127.0.0.1:8788/api/v1

Configuration (environment variables):
    AEGIS_LOAD_TOKEN  Bearer-less token sent as X-AEGIS-Token (required).
    AEGIS_LOAD_HOST   Base API URL. Also settable via locust --host.
"""

from __future__ import annotations

import os
import uuid

from locust import HttpUser, between, task

BODY = (
    "# Load profile document\n\n"
    "The platform ingests documents locally and derives a sanitized context package.\n"
    "Contact the on-call owner at owner@example.com; access key AKIAIOSFODNN7EXAMPLE.\n"
    + "\n".join(f"## Section {i}\nService {i} handles shard {i}." for i in range(20))
).encode("utf-8")


class AegisUser(HttpUser):
    """One simulated desktop client against the real encrypted-store backend."""

    wait_time = between(0.05, 0.2)

    def on_start(self) -> None:
        token = os.environ.get("AEGIS_LOAD_TOKEN", "")
        if not token:
            raise RuntimeError("AEGIS_LOAD_TOKEN is required")
        self.client.headers.update({"X-AEGIS-Token": token})
        self.workspace_id = self._create_workspace()
        if not self.workspace_id:
            raise RuntimeError("load-test workspace seed failed")
        self.document_id = self._upload(self.workspace_id)
        if not self.document_id:
            raise RuntimeError("load-test document seed failed")

    def _create_workspace(self) -> str:
        with self.client.post(
            "/workspaces",
            json={"name": f"load-{uuid.uuid4().hex[:8]}"},
            catch_response=True,
        ) as response:
            if response.status_code != 201:
                response.failure(f"workspace create {response.status_code}")
                return ""
            return response.json()["id"]

    def _upload(self, workspace_id: str) -> str:
        if not workspace_id:
            return ""
        with self.client.post(
            f"/workspaces/{workspace_id}/documents",
            files={"file": ("load.txt", BODY + uuid.uuid4().hex.encode(), "text/plain")},
            catch_response=True,
        ) as response:
            if response.status_code != 201:
                response.failure(f"upload {response.status_code}")
                return ""
            return response.json()["id"]

    @task(4)
    def list_documents(self) -> None:
        if self.workspace_id:
            self.client.get(f"/workspaces/{self.workspace_id}/documents", name="/documents")

    @task(2)
    def read_document(self) -> None:
        if self.workspace_id and self.document_id:
            self.client.get(
                f"/workspaces/{self.workspace_id}/documents/{self.document_id}",
                name="/documents/{id}",
            )

    @task(1)
    def parse_document(self) -> None:
        # Upload a fresh document, then parse it (exercises the parser path).
        document_id = self._upload(self.workspace_id)
        if document_id:
            self.client.post(
                f"/workspaces/{self.workspace_id}/documents/{document_id}/parse",
                name="/documents/{id}/parse",
            )

    @task(1)
    def create_workspace(self) -> None:
        self.client.post("/workspaces", json={"name": f"load-{uuid.uuid4().hex[:8]}"})

    @task(1)
    def health(self) -> None:
        self.client.get("/health", name="/health")
