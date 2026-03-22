"""Abstract interface for concert data sources and failover chain."""

from __future__ import annotations

import logging
import time
from abc import ABC, abstractmethod

import requests

from concert_helper import SourceUnavailableError
from concert_helper.models import Event, Venue

logger = logging.getLogger(__name__)

# Default retry policy
MAX_ATTEMPTS = 3
BASE_DELAY = 1.0
BACKOFF_FACTOR = 2.0
RETRYABLE_STATUS_CODES = frozenset({429, 500, 502, 503})
REQUEST_TIMEOUT = 10


class ConcertSource(ABC):
    """Abstract interface for concert data providers."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Human-readable name of this source."""

    @abstractmethod
    def get_events(self, venue: Venue) -> list[Event]:
        """Fetch upcoming events for a specific venue.

        Args:
            venue: The venue to query.

        Returns:
            A list of upcoming events. Returns an empty list (not an
            exception) if the source has no data for this venue.

        Raises:
            SourceUnavailableError: If the source cannot be reached
                after retries (triggers failover).
        """

    def _api_request(
        self,
        method: str,
        url: str,
        params: dict | None = None,
        **kwargs,
    ) -> requests.Response:
        """Make an API request with retry and timeout.

        Args:
            method: HTTP method (GET, POST, etc.).
            url: Request URL.
            params: Query parameters.
            **kwargs: Additional arguments for requests.

        Returns:
            The successful response.

        Raises:
            SourceUnavailableError: After all retries are exhausted.
        """
        session = requests.Session()
        last_exc: Exception | None = None

        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                resp = session.request(
                    method,
                    url,
                    params=params,
                    timeout=REQUEST_TIMEOUT,
                    **kwargs,
                )

                if resp.status_code in (401, 403):
                    logger.error(
                        "%s: authentication error (HTTP %d). "
                        "Check your API key.",
                        self.name,
                        resp.status_code,
                    )
                    raise SourceUnavailableError(
                        f"{self.name}: HTTP {resp.status_code}"
                    )

                if resp.status_code in RETRYABLE_STATUS_CODES:
                    delay = BASE_DELAY * (BACKOFF_FACTOR ** (attempt - 1))
                    logger.warning(
                        "%s: HTTP %d, retrying in %.1fs (attempt %d/%d)",
                        self.name,
                        resp.status_code,
                        delay,
                        attempt,
                        MAX_ATTEMPTS,
                    )
                    time.sleep(delay)
                    continue

                resp.raise_for_status()
                return resp

            except requests.Timeout as exc:
                logger.warning(
                    "%s: request timed out (attempt %d/%d)",
                    self.name,
                    attempt,
                    MAX_ATTEMPTS,
                )
                last_exc = exc
            except requests.RequestException as exc:
                if isinstance(exc, SourceUnavailableError):
                    raise
                logger.warning(
                    "%s: request failed: %s (attempt %d/%d)",
                    self.name,
                    exc,
                    attempt,
                    MAX_ATTEMPTS,
                )
                last_exc = exc

            if attempt < MAX_ATTEMPTS:
                delay = BASE_DELAY * (BACKOFF_FACTOR ** (attempt - 1))
                time.sleep(delay)

        raise SourceUnavailableError(
            f"{self.name}: all {MAX_ATTEMPTS} attempts failed: {last_exc}"
        )


class ConcertSourceChain:
    """Tries multiple ConcertSource implementations in priority order.

    For each venue, the chain calls sources in order until one returns
    results. If a source raises SourceUnavailableError, the chain moves
    to the next source. If a source returns an empty list (meaning it
    was reachable but had no data), the chain also tries the next source.
    """

    def __init__(self, sources: list[ConcertSource]) -> None:
        self._sources = sources

    def get_events(self, venue: Venue) -> tuple[list[Event], str]:
        """Returns (events, source_name) for the first source with results.

        If no source returns results, returns ([], "").
        """
        errors: list[str] = []

        for source in self._sources:
            try:
                events = source.get_events(venue)
                if events:
                    logger.info(
                        "Got %d events for %s from %s",
                        len(events),
                        venue.name,
                        source.name,
                    )
                    return events, source.name
                logger.debug(
                    "%s returned no events for %s, trying next source",
                    source.name,
                    venue.name,
                )
            except SourceUnavailableError as exc:
                logger.warning(
                    "%s unavailable for %s: %s",
                    source.name,
                    venue.name,
                    exc,
                )
                errors.append(f"{source.name}: {exc}")
            except Exception as exc:
                logger.error(
                    "%s unexpected error for %s: %s",
                    source.name,
                    venue.name,
                    exc,
                    exc_info=True,
                )
                errors.append(f"{source.name}: {exc}")

        if errors:
            logger.error(
                "All sources failed for %s: %s",
                venue.name,
                "; ".join(errors),
            )
        return [], ""
