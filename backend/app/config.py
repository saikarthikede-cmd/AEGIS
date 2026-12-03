"""Application configuration.

All configuration is resolved once at startup from environment variables
(prefixed ``AEGIS_``) and an optional ``.env`` file. Security-relevant
defaults are chosen to fail closed: Strict Local Mode is the default and
the backend binds to loopback only.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

OperatingMode = Literal["strict_local", "controlled_external"]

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


class Settings(BaseSettings):
    """Runtime settings for the AEGIS backend."""

    model_config = SettingsConfigDict(
        env_prefix="AEGIS_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "AEGIS"
    version: str = "0.1.0"
    environment: Literal["development", "test", "production"] = "development"

    operating_mode: OperatingMode = "strict_local"
    host: str = "127.0.0.1"
    port: int = Field(default=8765, ge=1, le=65535)

    data_dir: Path = Field(default_factory=_default_data_dir)
    dev_mode: bool = False
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    max_upload_mb: int = Field(default=50, ge=1, le=1024)
    extra_origins: str = ""
    # Escape hatch for controlled testing only. Never enable for real data:
    # a non-loopback bind exposes the API to the network.
    allow_non_loopback_bind: bool = False

    @model_validator(mode="after")
    def _enforce_loopback_bind(self) -> Settings:
        if not self.allow_non_loopback_bind and self.host not in _LOOPBACK_BIND_HOSTS:
            raise ValueError(
                "AEGIS_HOST must be a loopback address. "
                "Set AEGIS_ALLOW_NON_LOOPBACK_BIND=1 only for controlled testing."
            )
        return self

    @field_validator("data_dir", mode="after")
    @classmethod
    def _expand_data_dir(cls, value: Path) -> Path:
        return value.expanduser().resolve()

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
