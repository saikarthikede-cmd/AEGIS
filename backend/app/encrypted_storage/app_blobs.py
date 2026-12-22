"""Registry of application-level (non-workspace) encrypted blobs.

These live under ``<data>/blobs/_app_<purpose>/`` via
:meth:`BlobStoreFactory.for_purpose` and are key-bound to their purpose. Backup
already covers them (it archives every ``*.bin`` under the blob root); this
registry exists so master-key rotation re-encrypts them too, rather than leaving
them under the old key.

Add a ``(purpose, blob_id)`` entry here for every application-level blob so
rotation cannot silently skip it.
"""

from __future__ import annotations

from app.encrypted_storage.blob_store import BlobStoreFactory, PurposeBlobStore

# (purpose, blob_id) pairs for every application-level encrypted blob.
APP_BLOBS: tuple[tuple[str, str], ...] = (
    ("company-terms", "company-terms:v1"),
)


def app_store(blobs: BlobStoreFactory, purpose: str) -> PurposeBlobStore:
    """Return the purpose-scoped encrypted store for ``purpose``."""
    return blobs.for_purpose(purpose)
