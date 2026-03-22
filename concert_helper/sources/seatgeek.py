"""SeatGeek API concert source."""

from __future__ import annotations

import logging
from datetime import datetime

from concert_helper import SourceUnavailableError
from concert_helper.models import Artist, Event, Venue
from concert_helper.sources.base import ConcertSource

logger = logging.getLogger(__name__)

BASE_URL = "https://api.seatgeek.com/2"


class SeatGeekSource(ConcertSource):
    """Fetches events from the SeatGeek API."""

    def __init__(self, client_id: str) -> None:
        self._client_id = client_id

    @property
    def name(self) -> str:
        return "SeatGeek"

    def get_events(self, venue: Venue) -> list[Event]:
        """Fetch upcoming concert events for a venue from SeatGeek.

        Args:
            venue: Must have seatgeek_id set.

        Returns:
            List of events, or empty list if venue has no SeatGeek ID.
        """
        if not venue.seatgeek_id:
            return []

        if not self._client_id:
            raise SourceUnavailableError("SeatGeek client ID not configured")

        params = {
            "client_id": self._client_id,
            "venue.id": venue.seatgeek_id,
            "type": "concert",
            "sort": "datetime_utc.asc",
            "per_page": 50,
        }

        resp = self._api_request("GET", f"{BASE_URL}/events", params=params)
        data = resp.json()

        events = []
        for raw_event in data.get("events", []):
            event = self._parse_event(raw_event, venue)
            if event:
                events.append(event)

        return events

    def _parse_event(self, raw: dict, venue: Venue) -> Event | None:
        """Parse a single SeatGeek event into our Event model."""
        try:
            performers = raw.get("performers", [])
            if not performers:
                return None

            artist_name = performers[0].get("name", "Unknown Artist")

            date_str = raw.get("datetime_utc", "")
            if not date_str:
                return None
            event_date = datetime.fromisoformat(date_str.replace("Z", "+00:00"))

            ticket_url = raw.get("url")

            return Event(
                artist=Artist(name=artist_name),
                venue=venue,
                date=event_date,
                ticket_url=ticket_url,
                data_source="SeatGeek",
            )
        except (KeyError, ValueError) as exc:
            logger.warning("Failed to parse SeatGeek event: %s", exc)
            return None
