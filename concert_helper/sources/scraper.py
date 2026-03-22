"""Venue website scraper — fallback concert source."""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod

import requests
from bs4 import BeautifulSoup

from concert_helper.models import Event, Venue
from concert_helper.sources.base import ConcertSource

logger = logging.getLogger(__name__)


class VenueParser(ABC):
    """Parses events from a specific venue's website."""

    @abstractmethod
    def parse(self, html: str, venue: Venue) -> list[Event]:
        """Extract events from raw HTML.

        Args:
            html: Raw HTML of the venue's events page.
            venue: The venue being scraped.

        Returns:
            List of parsed events. Returns empty list on parse failure.
        """


# Registry of venue-specific parsers, keyed by venue name.
# Add new parsers here as needed.
SCRAPER_REGISTRY: dict[str, type[VenueParser]] = {
    # "Neumos": NeumosParser,  # Example — add real parsers as needed
}


class ScraperSource(ConcertSource):
    """Scrapes venue websites for event data.

    This is the lowest-priority source, used only when API sources
    fail or lack coverage for a venue.
    """

    @property
    def name(self) -> str:
        return "Scraper"

    def get_events(self, venue: Venue) -> list[Event]:
        """Scrape a venue's website for upcoming events.

        Args:
            venue: Must have scrape_url set, and a parser registered
                for the venue name.

        Returns:
            List of events, or empty list if scraping is not available.
        """
        if not venue.scrape_url:
            return []

        parser_cls = SCRAPER_REGISTRY.get(venue.name)
        if not parser_cls:
            logger.debug(
                "No scraper registered for venue: %s", venue.name
            )
            return []

        try:
            resp = requests.get(venue.scrape_url, timeout=10)
            resp.raise_for_status()
            parser = parser_cls()
            events = parser.parse(resp.text, venue)
            return events
        except requests.RequestException as exc:
            logger.warning(
                "Scraper failed for %s: %s", venue.name, exc
            )
            return []
        except Exception as exc:
            logger.warning(
                "Scraper parse error for %s: %s",
                venue.name,
                exc,
                exc_info=True,
            )
            return []
