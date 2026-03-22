"""Data models for Concert Helper."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class Venue:
    """A music venue."""

    name: str
    ticketmaster_id: str | None = None
    seatgeek_id: str | None = None
    scrape_url: str | None = None


@dataclass
class Track:
    """A single track with playback info."""

    name: str
    preview_url: str | None = None
    spotify_url: str | None = None


@dataclass
class Artist:
    """An artist with optional enrichment data."""

    name: str
    genres: list[str] = field(default_factory=list)
    popularity: int = 0
    spotify_url: str | None = None
    spotify_id: str | None = None
    top_tracks: list[Track] = field(default_factory=list)
    youtube_embed_url: str | None = None
    is_followed: bool = False


@dataclass
class Event:
    """A single concert/show."""

    artist: Artist
    venue: Venue
    date: datetime
    ticket_url: str | None = None
    data_source: str = ""
