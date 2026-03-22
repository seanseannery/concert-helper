"""Top-level pipeline coordinator."""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from concert_helper.config import Config
from concert_helper.enrichment.spotify import SpotifyEnricher
from concert_helper.enrichment.youtube import YouTubeEnricher
from concert_helper.follows.spotify_follows import SpotifyFollowsClient
from concert_helper.models import Artist, Event
from concert_helper.rendering.renderer import Renderer
from concert_helper.sources.base import ConcertSourceChain
from concert_helper.sources.dice import DiceSource
from concert_helper.sources.seatgeek import SeatGeekSource
from concert_helper.sources.scraper import ScraperSource
from concert_helper.sources.ticketmaster import TicketmasterSource

logger = logging.getLogger(__name__)


class Orchestrator:
    """Coordinates the full data pipeline from config to HTML output."""

    def __init__(self, config: Config) -> None:
        self._config = config
        self._source_chain = self._build_source_chain()
        self._renderer = Renderer(config)
        self._errors: list[str] = []

    def run(self) -> Path:
        """Execute the full pipeline. Returns path to generated HTML."""
        # 1. Fetch events from all venues
        all_events = self._fetch_all_events()
        logger.info("Collected %d total events", len(all_events))

        # 2. Enrich artists (unless --no-enrich)
        if not self._config.no_enrich:
            unique_artists = self._deduplicate_artists(all_events)
            logger.info("Enriching %d unique artists", len(unique_artists))
            self._enrich_artists(unique_artists)

            # 3. Mark followed artists
            if self._config.spotify_follow_highlight:
                self._mark_followed_artists(unique_artists)

        # 4. Render HTML
        output_path = self._renderer.render(all_events, self._errors)
        return output_path

    def _build_source_chain(self) -> ConcertSourceChain:
        """Build the failover source chain based on available API keys."""
        sources = []

        if self._config.ticketmaster_api_key:
            sources.append(
                TicketmasterSource(self._config.ticketmaster_api_key)
            )

        if self._config.seatgeek_client_id:
            sources.append(SeatGeekSource(self._config.seatgeek_client_id))

        if self._config.dice_api_token:
            sources.append(DiceSource(self._config.dice_api_token))

        sources.append(ScraperSource())

        return ConcertSourceChain(sources)

    def _fetch_all_events(self) -> list[Event]:
        """Fetch events from all configured venues sequentially."""
        all_events: list[Event] = []

        for venue in self._config.venues:
            logger.info("Fetching events for %s...", venue.name)
            events, source_name = self._source_chain.get_events(venue)

            if events:
                for event in events:
                    event.data_source = source_name
                all_events.extend(events)
            else:
                msg = f"No events found for {venue.name}"
                logger.warning(msg)
                self._errors.append(msg)

        return all_events

    def _deduplicate_artists(self, events: list[Event]) -> dict[str, Artist]:
        """Build a map of unique artists by normalized name.

        All events referencing the same artist share the same Artist instance.
        """
        artist_map: dict[str, Artist] = {}

        for event in events:
            key = event.artist.name.lower().strip()
            if key in artist_map:
                event.artist = artist_map[key]
            else:
                artist_map[key] = event.artist

        return artist_map

    def _enrich_artists(self, artists: dict[str, Artist]) -> None:
        """Enrich all artists with Spotify and YouTube metadata."""
        enrichers = []

        if self._config.spotify_client_id and self._config.spotify_client_secret:
            enrichers.append(
                SpotifyEnricher(
                    self._config.spotify_client_id,
                    self._config.spotify_client_secret,
                )
            )
        else:
            logger.warning("Spotify enrichment skipped: credentials not configured")

        if self._config.youtube_embeds and self._config.youtube_api_key:
            enrichers.append(YouTubeEnricher(self._config.youtube_api_key))
        else:
            logger.warning("YouTube enrichment skipped: API key not configured")

        if not enrichers:
            return

        artist_list = list(artists.values())

        # Run enrichment in parallel threads
        with ThreadPoolExecutor(max_workers=5) as pool:
            futures = {}
            for artist in artist_list:
                for enricher in enrichers:
                    future = pool.submit(enricher.enrich, artist)
                    futures[future] = (artist.name, type(enricher).__name__)

            for future in as_completed(futures):
                name, enricher_name = futures[future]
                try:
                    future.result()
                except Exception as exc:
                    logger.warning(
                        "%s enrichment failed for '%s': %s",
                        enricher_name,
                        name,
                        exc,
                    )

    def _mark_followed_artists(self, artists: dict[str, Artist]) -> None:
        """Mark artists that the user follows on Spotify."""
        if not (self._config.spotify_client_id and self._config.spotify_client_secret):
            return

        client = SpotifyFollowsClient(
            self._config.spotify_client_id,
            self._config.spotify_client_secret,
        )
        followed_ids = client.get_followed_artist_ids()

        if not followed_ids:
            return

        marked = 0
        for artist in artists.values():
            if artist.spotify_id and artist.spotify_id in followed_ids:
                artist.is_followed = True
                marked += 1

        logger.info("Marked %d artists as followed", marked)
