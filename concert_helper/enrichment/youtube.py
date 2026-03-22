"""YouTube Data API enricher — music video embeds."""

from __future__ import annotations

import logging

import requests

from concert_helper.enrichment.base import MusicEnricher
from concert_helper.models import Artist

logger = logging.getLogger(__name__)

API_BASE = "https://www.googleapis.com/youtube/v3"


class YouTubeEnricher(MusicEnricher):
    """Enriches artists with a YouTube music video embed URL.

    Uses YouTube Data API v3. Each search costs 100 quota units
    (10,000/day limit = ~100 searches/day).
    """

    def __init__(self, api_key: str) -> None:
        self._api_key = api_key
        self._quota_exhausted = False

    def enrich(self, artist: Artist) -> Artist:
        """Enrich an artist with a YouTube embed URL.

        Never raises — logs warnings on failure.
        """
        if self._quota_exhausted:
            return artist

        try:
            return self._do_enrich(artist)
        except requests.HTTPError as exc:
            if exc.response is not None and exc.response.status_code == 403:
                logger.warning(
                    "YouTube quota exhausted. Skipping remaining enrichment."
                )
                self._quota_exhausted = True
            else:
                logger.warning(
                    "YouTube enrichment failed for '%s': %s",
                    artist.name,
                    exc,
                )
            return artist
        except Exception as exc:
            logger.warning(
                "YouTube enrichment failed for '%s': %s", artist.name, exc
            )
            return artist

    def _do_enrich(self, artist: Artist) -> Artist:
        """Internal enrichment logic."""
        resp = requests.get(
            f"{API_BASE}/search",
            params={
                "key": self._api_key,
                "q": f"{artist.name} official music video",
                "type": "video",
                "maxResults": 1,
                "videoCategoryId": "10",
                "part": "snippet",
            },
            timeout=10,
        )
        resp.raise_for_status()
        data = resp.json()

        items = data.get("items", [])
        if not items:
            logger.debug("No YouTube results for '%s'", artist.name)
            return artist

        video_id = items[0].get("id", {}).get("videoId")
        if video_id:
            artist.youtube_embed_url = (
                f"https://www.youtube.com/embed/{video_id}"
            )

        return artist
