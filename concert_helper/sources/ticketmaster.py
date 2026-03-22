"""Ticketmaster Discovery API concert source."""

from __future__ import annotations

import logging
import time
from datetime import datetime

from concert_helper import SourceUnavailableError
from concert_helper.models import Artist, Event, Venue
from concert_helper.sources.base import ConcertSource

logger = logging.getLogger(__name__)

BASE_URL = "https://app.ticketmaster.com/discovery/v2"
RATE_LIMIT_DELAY = 0.2  # 200ms between calls (5 req/sec limit)


class TicketmasterSource(ConcertSource):
    """Fetches events from the Ticketmaster Discovery API."""

    def __init__(self, api_key: str) -> None:
        self._api_key = api_key

    @property
    def name(self) -> str:
        return "Ticketmaster"

    def get_events(self, venue: Venue) -> list[Event]:
        """Fetch upcoming music events for a venue from Ticketmaster.

        Args:
            venue: Must have ticketmaster_id set.

        Returns:
            List of events, or empty list if venue has no Ticketmaster ID.
        """
        if not venue.ticketmaster_id:
            return []

        if not self._api_key:
            raise SourceUnavailableError("Ticketmaster API key not configured")

        params = {
            "apikey": self._api_key,
            "venueId": venue.ticketmaster_id,
            "classificationName": "music",
            "sort": "date,asc",
            "size": 50,
        }

        resp = self._api_request("GET", f"{BASE_URL}/events.json", params=params)
        time.sleep(RATE_LIMIT_DELAY)

        data = resp.json()
        embedded = data.get("_embedded")
        if not embedded:
            return []

        events = []
        for raw_event in embedded.get("events", []):
            event = self._parse_event(raw_event, venue)
            if event:
                events.append(event)

        return events

    def _parse_event(self, raw: dict, venue: Venue) -> Event | None:
        """Parse a single Ticketmaster event into our Event model."""
        try:
            # Extract artist name from attractions
            attractions = (
                raw.get("_embedded", {}).get("attractions", [])
            )
            if attractions:
                artist_name = attractions[0].get("name", "")
            else:
                artist_name = raw.get("name", "Unknown Artist")

            # Extract date
            dates = raw.get("dates", {}).get("start", {})
            date_str = dates.get("dateTime") or dates.get("localDate")
            if not date_str:
                return None

            if "T" in date_str:
                event_date = datetime.fromisoformat(
                    date_str.replace("Z", "+00:00")
                )
            else:
                event_date = datetime.fromisoformat(date_str)

            # Extract ticket URL
            ticket_url = raw.get("url")

            return Event(
                artist=Artist(name=artist_name),
                venue=venue,
                date=event_date,
                ticket_url=ticket_url,
                data_source="Ticketmaster",
            )
        except (KeyError, ValueError) as exc:
            logger.warning("Failed to parse Ticketmaster event: %s", exc)
            return None

    @staticmethod
    def lookup_venues(api_key: str, query: str) -> list[dict]:
        """Search Ticketmaster for venues by name.

        Args:
            api_key: Ticketmaster API key.
            query: Venue name to search for.

        Returns:
            List of dicts with 'name', 'id', 'city', 'state' keys.
        """
        import requests

        resp = requests.get(
            f"{BASE_URL}/venues.json",
            params={
                "apikey": api_key,
                "keyword": query,
                "size": 10,
            },
            timeout=10,
        )
        resp.raise_for_status()

        data = resp.json()
        embedded = data.get("_embedded", {})
        results = []
        for v in embedded.get("venues", []):
            results.append({
                "name": v.get("name", ""),
                "id": v.get("id", ""),
                "city": v.get("city", {}).get("name", ""),
                "state": v.get("state", {}).get("name", ""),
            })
        return results
