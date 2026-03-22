"""Abstract interface for music metadata enrichers."""

from __future__ import annotations

from abc import ABC, abstractmethod

from concert_helper.models import Artist


class MusicEnricher(ABC):
    """Abstract interface for music metadata providers."""

    @abstractmethod
    def enrich(self, artist: Artist) -> Artist:
        """Add music metadata to an artist.

        Args:
            artist: Artist with at minimum a name set.

        Returns:
            The same Artist instance with enrichment fields populated.
            Fields that cannot be populated are left at their defaults.
            Must not raise — enrichment failures are logged and swallowed.
        """
