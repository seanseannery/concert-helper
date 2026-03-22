"""DICE.fm GraphQL API concert source.

DICE's GraphQL schema exposes a Venue type but only as a nested field on
Events — there is no top-level venue query or VenueWhereInput filter.
To find events at a specific venue, we fetch all approved events once and
cache the response, then filter by venue name for each get_events() call.
"""

from __future__ import annotations

import logging
from datetime import datetime

from concert_helper import SourceUnavailableError
from concert_helper.models import Artist, Event, Venue
from concert_helper.sources.base import ConcertSource

logger = logging.getLogger(__name__)

GRAPHQL_URL = "https://partners-endpoint.dice.fm/graphql"

EVENTS_QUERY = """
query($first: Int, $where: EventWhereInput) {
  viewer {
    events(first: $first, where: $where) {
      totalCount
      pageInfo { endCursor hasNextPage }
      edges {
        node {
          id
          name
          startDatetime
          endDatetime
          url
          artists { name }
          venues { name displayedAddress city }
        }
      }
    }
  }
}
"""


class DiceSource(ConcertSource):
    """Fetches events from the DICE.fm GraphQL API.

    Since DICE has no venue-level query, this source fetches all approved
    events once (on first call) and caches them. Subsequent get_events()
    calls filter the cached data by venue name — no extra API calls.
    """

    def __init__(self, api_token: str) -> None:
        self._api_token = api_token
        self._cached_edges: list[dict] | None = None
        self._fetch_failed = False

    @property
    def name(self) -> str:
        return "DICE"

    def get_events(self, venue: Venue) -> list[Event]:
        """Return events matching the venue name from DICE.

        Args:
            venue: Matched by substring against DICE venue names.

        Returns:
            List of events at the matching venue.
        """
        if not self._api_token:
            raise SourceUnavailableError("DICE API token not configured")

        if self._fetch_failed:
            raise SourceUnavailableError("DICE: previous fetch failed")

        edges = self._get_all_edges()
        venue_lower = venue.name.lower()

        events = []
        for edge in edges:
            node = edge.get("node", {})
            event = self._parse_event(node, venue, venue_lower)
            if event:
                events.append(event)

        return events

    def _get_all_edges(self) -> list[dict]:
        """Fetch all events from DICE, caching the result."""
        if self._cached_edges is not None:
            return self._cached_edges

        try:
            resp = self._api_request(
                "POST",
                GRAPHQL_URL,
                json={
                    "query": EVENTS_QUERY,
                    "variables": {
                        "first": 100,
                        "where": {"state": "APPROVED"},
                    },
                },
                headers={"Authorization": f"Bearer {self._api_token}"},
            )

            data = resp.json()

            if "errors" in data:
                msgs = "; ".join(
                    e.get("message", "") for e in data["errors"]
                )
                raise SourceUnavailableError(f"DICE GraphQL error: {msgs}")

            self._cached_edges = (
                data.get("data", {})
                .get("viewer", {})
                .get("events", {})
                .get("edges", [])
            )
            logger.info(
                "DICE: fetched %d total events", len(self._cached_edges)
            )
            return self._cached_edges

        except SourceUnavailableError:
            self._fetch_failed = True
            raise

    def _parse_event(
        self, node: dict, venue: Venue, venue_lower: str
    ) -> Event | None:
        """Parse a DICE event node, returning None if venue doesn't match."""
        try:
            dice_venues = node.get("venues", [])
            if not any(
                venue_lower in v.get("name", "").lower()
                for v in dice_venues
            ):
                return None

            artists = node.get("artists", [])
            artist_name = (
                artists[0].get("name", "") if artists
                else node.get("name", "Unknown Artist")
            )

            date_str = node.get("startDatetime", "")
            if not date_str:
                return None
            event_date = datetime.fromisoformat(
                date_str.replace("Z", "+00:00")
            )

            return Event(
                artist=Artist(name=artist_name),
                venue=venue,
                date=event_date,
                ticket_url=node.get("url"),
                data_source="DICE",
            )
        except (KeyError, ValueError) as exc:
            logger.warning("Failed to parse DICE event: %s", exc)
            return None
