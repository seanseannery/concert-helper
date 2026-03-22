"""Spotify followed-artist retrieval via OAuth."""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path

import requests

logger = logging.getLogger(__name__)

AUTH_URL = "https://accounts.spotify.com/api/token"
AUTHORIZE_URL = "https://accounts.spotify.com/authorize"
API_BASE = "https://api.spotify.com/v1"
TOKEN_FILE = Path(".spotify_token.json")
REDIRECT_URI = "http://localhost:8888/callback"
SCOPE = "user-follow-read"


class SpotifyFollowsClient:
    """Retrieves the user's followed artists from Spotify.

    Uses Authorization Code flow with persistent refresh token.
    """

    def __init__(self, client_id: str, client_secret: str) -> None:
        self._client_id = client_id
        self._client_secret = client_secret
        self._access_token: str | None = None
        self._token_expires: float = 0

    def get_followed_artist_ids(self) -> set[str]:
        """Returns Spotify artist IDs the user follows.

        Returns an empty set (not an exception) if auth is unavailable.
        """
        try:
            self._load_token()
            if not self._access_token:
                logger.warning(
                    "Spotify user auth not configured. "
                    "Run with OAuth setup to enable follow highlighting. "
                    "Skipping followed-artist detection."
                )
                return set()
            return self._fetch_all_followed()
        except Exception as exc:
            logger.warning(
                "Spotify follows lookup failed: %s. "
                "Disabling follow highlighting for this run.",
                exc,
            )
            return set()

    def _load_token(self) -> None:
        """Load and refresh the stored OAuth token."""
        if not TOKEN_FILE.exists():
            return

        try:
            data = json.loads(TOKEN_FILE.read_text())
        except (json.JSONDecodeError, OSError):
            logger.warning("Could not read %s", TOKEN_FILE)
            return

        refresh_token = data.get("refresh_token")
        if not refresh_token:
            return

        # Always refresh — access tokens are short-lived
        self._refresh(refresh_token)

    def _refresh(self, refresh_token: str) -> None:
        """Exchange a refresh token for a new access token."""
        resp = requests.post(
            AUTH_URL,
            data={
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
            },
            auth=(self._client_id, self._client_secret),
            timeout=10,
        )
        resp.raise_for_status()
        data = resp.json()
        self._access_token = data["access_token"]
        self._token_expires = time.time() + data.get("expires_in", 3600) - 60

        # Persist updated refresh token if provided
        new_refresh = data.get("refresh_token", refresh_token)
        TOKEN_FILE.write_text(
            json.dumps({
                "refresh_token": new_refresh,
                "access_token": self._access_token,
            })
        )

    def _fetch_all_followed(self) -> set[str]:
        """Paginate through all followed artists."""
        headers = {"Authorization": f"Bearer {self._access_token}"}
        artist_ids: set[str] = set()
        after: str | None = None

        while True:
            params: dict[str, str | int] = {"type": "artist", "limit": 50}
            if after:
                params["after"] = after

            resp = requests.get(
                f"{API_BASE}/me/following",
                params=params,
                headers=headers,
                timeout=10,
            )
            resp.raise_for_status()
            data = resp.json()

            artists_data = data.get("artists", {})
            for artist in artists_data.get("items", []):
                artist_ids.add(artist["id"])

            # Check for next page
            cursors = artists_data.get("cursors", {})
            after = cursors.get("after")
            if not after:
                break

        logger.info("Found %d followed artists on Spotify", len(artist_ids))
        return artist_ids
