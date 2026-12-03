"""Security tests proving workspace blob isolation."""

from __future__ import annotations

import pytest

from app.encrypted_storage.blob_store import BlobNotFoundError, BlobStoreError

pytestmark = pytest.mark.security


def test_blobs_are_scoped_per_workspace(client, app, workspace) -> None:
    other = client.post("/api/v1/workspaces", json={"name": "Other"}).json()

    first = app.state.blobs.for_workspace(workspace["id"])
    second = app.state.blobs.for_workspace(other["id"])
    first.put("shared-id", b"first workspace content")

    with pytest.raises(BlobStoreError):
        second.get("shared-id")


def test_deleted_workspace_cannot_be_reused_for_access(client, app, workspace) -> None:
    store = app.state.blobs.for_workspace(workspace["id"])
    store.put("doc", b"content")
    client.delete(f"/api/v1/workspaces/{workspace['id']}")
    # The descriptor still exists in memory, but the data must be gone.
    with pytest.raises(BlobNotFoundError):
        store.get("doc")
