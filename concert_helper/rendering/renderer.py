"""Jinja2 HTML renderer for concert listings."""

from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path

from jinja2 import Environment, FileSystemLoader

from concert_helper.config import Config
from concert_helper.models import Event

logger = logging.getLogger(__name__)

TEMPLATE_DIR = Path(__file__).parent / "templates"


class Renderer:
    """Renders concert events to a static HTML page."""

    def __init__(self, config: Config) -> None:
        self._config = config
        self._env = Environment(
            loader=FileSystemLoader(str(TEMPLATE_DIR)),
            autoescape=True,
        )

    def render(
        self,
        events: list[Event],
        errors: list[str] | None = None,
    ) -> Path:
        """Render events to an HTML file.

        Args:
            events: All collected events (may be empty).
            errors: Data source error messages to show in banner.

        Returns:
            Path to the generated HTML file.
        """
        template = self._env.get_template("index.html.j2")

        # Build JSON data for client-side sort/filter
        events_json = self._events_to_json(events)

        # Collect unique genres and venues for filter dropdowns
        all_genres: set[str] = set()
        all_venues: set[str] = set()
        for event in events:
            all_genres.update(event.artist.genres)
            all_venues.add(event.venue.name)

        html = template.render(
            events_json=json.dumps(events_json, default=str),
            all_genres=sorted(all_genres),
            all_venues=sorted(all_venues),
            default_sort=self._config.sort_by,
            show_youtube=self._config.youtube_embeds,
            errors=errors or [],
            generated_at=datetime.now().strftime("%Y-%m-%d %H:%M"),
        )

        output_path = self._config.output_path
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(html)

        logger.info("Generated %s (%d events)", output_path, len(events))
        return output_path

    def _events_to_json(self, events: list[Event]) -> list[dict]:
        """Convert events to JSON-serializable dicts."""
        result = []
        for event in events:
            tracks = []
            for t in event.artist.top_tracks:
                tracks.append({
                    "name": t.name,
                    "preview_url": t.preview_url,
                    "spotify_url": t.spotify_url,
                })

            result.append({
                "artist_name": event.artist.name,
                "genres": event.artist.genres,
                "popularity": event.artist.popularity,
                "spotify_url": event.artist.spotify_url,
                "top_tracks": tracks,
                "youtube_embed_url": event.artist.youtube_embed_url,
                "is_followed": event.artist.is_followed,
                "venue_name": event.venue.name,
                "date": event.date.isoformat(),
                "date_display": event.date.strftime("%a %b %d, %Y"),
                "time_display": event.date.strftime("%I:%M %p")
                if event.date.hour > 0
                else "",
                "ticket_url": event.ticket_url,
                "data_source": event.data_source,
            })
        return result
