"""Load IGDB credentials from a local .env file."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent
CACHE_DIR = ROOT_DIR / "cache" / "covers"
EXPORTS_DIR = ROOT_DIR / "exports"


@dataclass(frozen=True)
class Settings:
    client_id: str
    client_secret: str

    @property
    def has_credentials(self) -> bool:
        return bool(self.client_id and self.client_secret)


def load_settings() -> Settings:
    load_dotenv(ROOT_DIR / ".env")
    return Settings(
        client_id=os.getenv("IGDB_CLIENT_ID", "").strip(),
        client_secret=os.getenv("IGDB_CLIENT_SECRET", "").strip(),
    )


def ensure_runtime_dirs() -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
