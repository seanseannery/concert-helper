"""Spotify Web API enricher — artist metadata and top tracks."""

from __future__ import annotations

import logging
import time

import requests

from concert_helper.enrichment.base import MusicEnricher
from concert_helper.models import Artist, Track

logger = logging.getLogger(__name__)

AUTH_URL = "https://accounts.spotify.com/api/token"
API_BASE = "https://api.spotify.com/v1"


class SpotifyEnricher(MusicEnricher):
    """Enriches artists with Spotify metadata.

    Uses Client Credentials flow (no user auth needed).
    Populates: genres, popularity, top_tracks, spotify_url, spotify_id.
    """

    def __init__(self, client_id: str, client_secret: str) -> None:
        self._client_id = client_id
        self._client_secret = client_secret
        self._access_token: str | None = None
        self._token_expires: float = 0

    def _ensure_token(self) -> str:
        """Get a valid access token, refreshing if needed."""
        if self._access_token and time.time() < self._token_expires:
            return self._access_token

        resp = requests.post(
            AUTH_URL,
            data={"grant_type": "client_credentials"},
            auth=(self._client_id, self._client_secret),
            timeout=10,
        )
        resp.raise_for_status()
        data = resp.json()
        self._access_token = data["access_token"]
        self._token_expires = time.time() + data.get("expires_in", 3600) - 60
        return self._access_token

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._ensure_token()}"}

    def enrich(self, artist: Artist) -> Artist:
        """Enrich an artist with Spotify metadata.

        Never raises — logs warnings on failure.
        """
        try:
            return self._do_enrich(artist)
        except Exception as exc:
            logger.warning(
                "Spotify enrichment failed for '%s': %s", artist.name, exc
            )
            return artist

    def _do_enrich(self, artist: Artist) -> Artist:
        """Internal enrichment logic."""
        # Search for artist
        resp = requests.get(
            f"{API_BASE}/search",
            params={
                "q": artist.name,
                "type": "artist",
                "limit": 1,
            },
            headers=self._headers(),
            timeout=10,
        )
        resp.raise_for_status()
        data = resp.json()

        items = data.get("artists", {}).get("items", [])
        if not items:
            logger.debug("No Spotify results for '%s'", artist.name)
            return artist

        sp_artist = items[0]
        artist.spotify_id = sp_artist["id"]
        artist.spotify_url = sp_artist.get("external_urls", {}).get("spotify")
        artist.genres = sp_artist.get("genres", [])
        artist.popularity = sp_artist.get("followers", {}).get("total", 0)

        # Fetch top tracks
        self._fetch_top_tracks(artist)

        return artist

    def _fetch_top_tracks(self, artist: Artist) -> None:
        """Fetch top 3 tracks for an artist."""
        if not artist.spotify_id:
            return

        try:
            resp = requests.get(
                f"{API_BASE}/artists/{artist.spotify_id}/top-tracks",
                params={"market": "US"},
                headers=self._headers(),
                timeout=10,
            )
            resp.raise_for_status()
            data = resp.json()

            tracks = []
            for t in data.get("tracks", [])[:3]:
                tracks.append(
                    Track(
                        name=t.get("name", ""),
                        preview_url=t.get("preview_url"),
                        spotify_url=t.get("external_urls", {}).get("spotify"),
                    )
                )
            artist.top_tracks = tracks
        except Exception as exc:
            logger.warning(
                "Failed to fetch top tracks for '%s': %s", artist.name, exc
            )
