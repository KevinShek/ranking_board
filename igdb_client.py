"""IGDB API client with Twitch OAuth token caching."""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from typing import Any

import requests

TOKEN_URL = "https://id.twitch.tv/oauth2/token"
API_BASE = "https://api.igdb.com/v4"
IMAGE_BASE = "https://images.igdb.com/igdb/image/upload"


@dataclass(frozen=True)
class GameResult:
    id: int
    name: str
    image_id: str | None = None


class IgdbError(Exception):
    """Raised when an IGDB or Twitch request fails."""


class IgdbClient:
    def __init__(self, client_id: str, client_secret: str, timeout: float = 15.0) -> None:
        self._client_id = client_id
        self._client_secret = client_secret
        self._timeout = timeout
        self._token: str | None = None
        self._token_expires_at: float = 0.0
        self._session = requests.Session()

    def _ensure_token(self) -> str:
        if self._token and time.time() < self._token_expires_at:
            return self._token

        response = self._session.post(
            TOKEN_URL,
            params={
                "client_id": self._client_id,
                "client_secret": self._client_secret,
                "grant_type": "client_credentials",
            },
            timeout=self._timeout,
        )
        if response.status_code != 200:
            raise IgdbError(f"Twitch auth failed ({response.status_code}): {response.text}")

        payload = response.json()
        token = payload.get("access_token")
        expires_in = int(payload.get("expires_in", 0))
        if not token:
            raise IgdbError("Twitch auth response missing access_token")

        self._token = token
        self._token_expires_at = time.time() + max(expires_in - 60, 30)
        return token

    def _headers(self) -> dict[str, str]:
        return {
            "Client-ID": self._client_id,
            "Authorization": f"Bearer {self._ensure_token()}",
            "Accept": "application/json",
        }

    def _post(self, endpoint: str, body: str) -> list[dict[str, Any]]:
        url = f"{API_BASE}/{endpoint}"
        response = self._session.post(
            url,
            headers=self._headers(),
            data=body,
            timeout=self._timeout,
        )
        if response.status_code != 200:
            raise IgdbError(f"IGDB {endpoint} failed ({response.status_code}): {response.text}")
        data = response.json()
        if not isinstance(data, list):
            raise IgdbError(f"Unexpected IGDB response for {endpoint}")
        return data

    @staticmethod
    def cover_url(image_id: str, size: str = "cover_big_2x") -> str:
        return f"{IMAGE_BASE}/t_{size}/{image_id}.jpg"

    def search_games(self, query: str, limit: int = 10) -> list[GameResult]:
        cleaned = query.strip()
        if not cleaned:
            return []

        safe = cleaned.replace('"', "")
        body = (
            f'search "{safe}"; '
            f"fields name, cover.image_id; "
            f"limit {max(1, min(limit, 25))};"
        )
        rows = self._post("games", body)
        results: list[GameResult] = []
        for row in rows:
            cover = row.get("cover") or {}
            image_id = cover.get("image_id") if isinstance(cover, dict) else None
            name = row.get("name")
            game_id = row.get("id")
            if name is None or game_id is None:
                continue
            results.append(GameResult(id=int(game_id), name=str(name), image_id=image_id))
        return results

    def find_best_match(self, name: str) -> GameResult | None:
        results = self.search_games(name, limit=5)
        if not results:
            return None

        needle = _normalize(name)
        for result in results:
            if _normalize(result.name) == needle:
                return result
        return results[0]


_NORMALIZE_RE = re.compile(r"[^a-z0-9]+")


def _normalize(value: str) -> str:
    return _NORMALIZE_RE.sub("", value.casefold())
