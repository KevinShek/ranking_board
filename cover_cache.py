"""Download and cache IGDB cover images on disk."""

from __future__ import annotations

from pathlib import Path

import requests

from config import CACHE_DIR
from igdb_client import IgdbClient


class CoverCache:
    def __init__(self, cache_dir: Path | None = None, timeout: float = 20.0) -> None:
        self.cache_dir = cache_dir or CACHE_DIR
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._timeout = timeout
        self._session = requests.Session()

    def path_for(self, image_id: str, size: str = "cover_big") -> Path:
        safe_size = size.replace("/", "_")
        return self.cache_dir / f"{image_id}_{safe_size}.jpg"

    def get(self, image_id: str, size: str = "cover_big") -> Path | None:
        if not image_id:
            return None

        path = self.path_for(image_id, size)
        if path.is_file() and path.stat().st_size > 0:
            return path

        url = IgdbClient.cover_url(image_id, size=size)
        try:
            response = self._session.get(url, timeout=self._timeout)
            response.raise_for_status()
        except requests.RequestException:
            return None

        path.write_bytes(response.content)
        return path
