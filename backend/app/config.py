"""Application configuration.

All configuration is resolved once at startup from environment variables
(prefixed ``AEGIS_``) and an optional ``.env`` file. Security-relevant
defaults are chosen to fail closed: Strict Local Mode is the default and
the backend binds to loopback only.
"""

from __future__ import annotations

import os
import sys
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.paths import is_frozen
from app.version import __version__

OperatingMode = Literal["strict_local", "controlled_external"]

# Must match app.local_intelligence.model_provisioning.MANIFEST_NAME. Kept as a
# literal here so config import stays light (model_provisioning pulls in the
# huggingface_hub client, which is only needed when actually provisioning).
_MODEL_MANIFEST_NAME = "aegis-model-manifest.json"

# The backend is a local component. Binding elsewhere is a deliberate opt-out,
# not a supported deployment.
_LOOPBACK_BIND_HOSTS = {"127.0.0.1", "localhost", "::1"}

# Origins used by Tauri 2 on Windows (custom protocol) and by the Vite dev
# server. Anything else must be added explicitly through AEGIS_EXTRA_ORIGINS.
_TAURI_ORIGINS = (
    "tauri://localhost",
    "http://tauri.localhost",
    "https://tauri.localhost",
)
_DEV_ORIGINS = (
    "http://localhost:5173",
    "http://127.0.0.1:5173",
)


def _default_data_dir() -> Path:
    local_appdata = os.environ.get("LOCALAPPDATA")
    if local_appdata:
        return Path(local_appdata) / "AEGIS"
    return Path.home() / ".local" / "share" / "aegis"


def _has_model_manifest(directory: Path) -> bool:
    """True when ``directory`` holds a provisioned model (manifest present).

    Deliberately does not verify hashes: this only selects a candidate cache
    directory. The full hash verification happens in ``verify_model_snapshot``
    when the model is actually loaded.
    """
    try:
        return (directory / _MODEL_MANIFEST_NAME).is_file()
    except OSError:
        return False


# Must match app.privacy_engine.name_model.MANIFEST_NAME. Kept as a literal so
# config import stays light (names.py pulls in Presidio/spaCy lazily).
_NAME_MANIFEST_NAME = "aegis-name-model-manifest.json"


def _has_name_manifest(directory: Path) -> bool:
    """True when ``directory`` holds a provisioned name model (manifest present)."""
    try:
        return (directory / _NAME_MANIFEST_NAME).is_file()
    except OSError:
        return False


class Settings(BaseSettings):
    """Runtime settings for the AEGIS backend."""

    model_config = SettingsConfigDict(
        env_prefix="AEGIS_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "AEGIS"
    version: str = Field(
        default_factory=lambda: os.environ.get("AEGIS_BUILD_VERSION", __version__)
    )
    environment: Literal["development", "test", "production"] = "development"

    operating_mode: OperatingMode = "strict_local"
    host: str = "127.0.0.1"
    port: int = Field(default=8765, ge=1, le=65535)

    data_dir: Path = Field(default_factory=_default_data_dir)
    dev_mode: bool = False
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    # Emit structured single-line JSON logs (local-only; nothing is shipped).
    log_json: bool = False

    embedding_model: str = "BAAI/bge-small-en-v1.5"
    embedding_model_cache: Path | None = None
    # v1.2 D4: offline person-name detection via a bundled, hash-verified spaCy
    # model. Enabled by default; when enabled but the model cannot load, detection
    # fails closed (a clear error) rather than silently skipping names.
    name_detection_enabled: bool = True
    name_model_cache: Path | None = None
    # External transmission stays disabled unless an operator explicitly enables
    # it after G4 approval. The gateway also checks this flag at send time.
    external_egress_enabled: bool = False
    # When true, the user controls sending from Settings and their stored choice
    # (see app.core.app_settings) is authoritative. Release builds set this; in a
    # source checkout it is off and external_egress_enabled applies.
    egress_user_controlled: bool = False
    groq_model: str = "openai/gpt-oss-20b"
    # Reasoning-effort hint sent to Groq for reasoning models. "low" keeps hidden
    # reasoning bounded so the answer is not starved by the completion budget.
    # Empty string means "omit the field and use the provider default".
    groq_reasoning_effort: str = "low"
    # Anti-mosaic bound (policy rule R11): maximum cumulative allowed disclosure
    # bytes per workspace. None disables the bound.
    disclosure_cumulative_limit_bytes: int | None = Field(default=100_000, ge=0)

    max_upload_mb: int = Field(default=50, ge=1, le=1024)
    parser_timeout_seconds: float = Field(default=30.0, ge=1.0, le=120.0)
    # Per-process request throttling (loopback, single-user). Guards the single
    # SQLite writer against runaway client loops. 0 disables a limit.
    rate_limit_per_minute: int = Field(default=1200, ge=0, le=1_000_000)
    rate_limit_writes_per_minute: int = Field(default=300, ge=0, le=1_000_000)
    extra_origins: str = ""
    # Escape hatch for controlled testing only. Never enable for real data:
    # a non-loopback bind exposes the API to the network.
    allow_non_loopback_bind: bool = False
    # Non-Windows development only: permit an in-memory provider credential store.
    # Credentials are lost on restart; never enable this for production or real keys.
    allow_in_memory_credentials: bool = False
    # Non-Windows development only: permit a plaintext file-backed keyring when
    # DPAPI is unavailable. Ignored on Windows, which always uses DPAPI.
    allow_file_key: bool = False
    # Test-only: replace the provider HTTP transport with an in-process mock so the
    # real backend can be exercised end to end without any network. Refused unless
    # the environment is development or test; never enable for real data.
    mock_provider: bool = False
    # Test-only deterministic embedding provider; lets integration tests exercise
    # the real index/preview routes without downloading model weights.
    mock_embeddings: bool = False
    # Test-only: comma-separated phrases the mocked provider must never receive.
    # The mock only reports present/absent; it never echoes a value.
    mock_provider_forbid: str = ""

    @model_validator(mode="after")
    def _enforce_loopback_bind(self) -> Settings:
        if not self.allow_non_loopback_bind and self.host not in _LOOPBACK_BIND_HOSTS:
            raise ValueError(
                "AEGIS_HOST must be a loopback address. "
                "Set AEGIS_ALLOW_NON_LOOPBACK_BIND=1 only for controlled testing."
            )
        return self

    @model_validator(mode="after")
    def _refuse_test_mocks_in_production(self) -> Settings:
        if self.environment == "production" and (self.mock_provider or self.mock_embeddings):
            raise ValueError("AEGIS test mocks are not permitted in production")
        return self

    @field_validator("data_dir", mode="after")
    @classmethod
    def _expand_data_dir(cls, value: Path) -> Path:
        return value.expanduser().resolve()

    @field_validator("embedding_model_cache", mode="after")
    @classmethod
    def _expand_embedding_cache(cls, value: Path | None) -> Path | None:
        return value.expanduser().resolve() if value else None

    @property
    def effective_embedding_cache(self) -> Path:
        """Resolve the embedding-model cache directory, in priority order.

        1. An explicit ``embedding_model_cache`` always wins.
        2. A provisioned copy under the data directory (has a manifest).
        3. The copy bundled in the installer (``sys._MEIPASS``) when frozen and
           it has a manifest.
        4. Otherwise the data-directory path (where provisioning will write).

        Only a directory that carries the model manifest counts as provisioned,
        so an empty or partial directory never shadows a usable copy.
        """
        if self.embedding_model_cache is not None:
            return self.embedding_model_cache
        data_cache = self.data_dir / "models" / "fastembed"
        if _has_model_manifest(data_cache):
            return data_cache
        bundled = self._bundled_embedding_cache
        if bundled is not None and _has_model_manifest(bundled):
            return bundled
        return data_cache

    @property
    def _bundled_embedding_cache(self) -> Path | None:
        """The read-only model copy shipped inside the frozen installer, if any."""
        if not is_frozen():
            return None
        meipass = getattr(sys, "_MEIPASS", None)
        if not meipass:
            return None
        return Path(meipass) / "models" / "fastembed"

    @property
    def effective_name_model_cache(self) -> Path:
        """Resolve the name-model snapshot directory, in priority order.

        1. An explicit ``name_model_cache`` always wins.
        2. A provisioned copy under the data directory (has a manifest).
        3. The copy bundled in the installer (``sys._MEIPASS``) when frozen and
           it has a manifest.
        4. Otherwise the data-directory path (where provisioning will write).
        """
        if self.name_model_cache is not None:
            return self.name_model_cache
        data_cache = self.data_dir / "models" / "spacy"
        if _has_name_manifest(data_cache):
            return data_cache
        bundled = self._bundled_name_model_cache
        if bundled is not None and _has_name_manifest(bundled):
            return bundled
        return data_cache

    @property
    def _bundled_name_model_cache(self) -> Path | None:
        """The read-only name-model copy shipped inside the frozen installer."""
        if not is_frozen():
            return None
        meipass = getattr(sys, "_MEIPASS", None)
        if not meipass:
            return None
        return Path(meipass) / "models" / "spacy"

    @property
    def allowed_origins(self) -> list[str]:
        origins = list(_TAURI_ORIGINS)
        if self.environment != "production" or self.dev_mode:
            origins.extend(_DEV_ORIGINS)
        origins.extend(o.strip() for o in self.extra_origins.split(",") if o.strip())
        return origins

    @property
    def secrets_dir(self) -> Path:
        return self.data_dir / "secrets"

    @property
    def blobs_dir(self) -> Path:
        return self.data_dir / "blobs"

    @property
    def database_path(self) -> Path:
        return self.data_dir / "aegis.db"

    @property
    def dev_token_path(self) -> Path:
        return self.secrets_dir / "dev_token.txt"

    def ensure_directories(self) -> None:
        """Create the data layout with restrictive permissions."""
        for directory in (self.data_dir, self.secrets_dir, self.blobs_dir):
            directory.mkdir(parents=True, exist_ok=True)
        if os.name == "posix":  # pragma: no cover - Windows is the target platform
            os.chmod(self.data_dir, 0o700)
            os.chmod(self.secrets_dir, 0o700)
            os.chmod(self.blobs_dir, 0o700)


@lru_cache
def get_settings() -> Settings:
    return Settings()
