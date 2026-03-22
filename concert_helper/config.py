"""Configuration loading and validation."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from dotenv import load_dotenv

from concert_helper import ConfigError
from concert_helper.models import Venue

logger = logging.getLogger(__name__)


@dataclass
class Config:
    """Validated application configuration."""

    venues: list[Venue]
    sort_by: str = "date"
    spotify_follow_highlight: bool = True
    youtube_embeds: bool = True
    output_path: Path = Path("output/index.html")

    # API keys (loaded from .env)
    ticketmaster_api_key: str = ""
    seatgeek_client_id: str = ""
    spotify_client_id: str = ""
    spotify_client_secret: str = ""
    youtube_api_key: str = ""
    dice_api_token: str = ""

    # Runtime flags
    verbose: bool = False
    no_enrich: bool = False


def load_config(
    config_path: str = "config.yaml",
    output_override: str | None = None,
    verbose: bool = False,
    no_enrich: bool = False,
) -> Config:
    """Load and validate configuration from YAML and environment.

    Args:
        config_path: Path to config.yaml.
        output_override: Override output file path from CLI.
        verbose: Enable debug logging.
        no_enrich: Skip music enrichment.

    Returns:
        A validated Config instance.

    Raises:
        ConfigError: If the config file is missing or invalid.
    """
    load_dotenv()

    path = Path(config_path)
    if not path.exists():
        raise ConfigError(
            f"Config file not found: {path}. "
            "Copy config.yaml.example to config.yaml and edit it."
        )

    try:
        raw = yaml.safe_load(path.read_text())
    except yaml.YAMLError as exc:
        raise ConfigError(f"Invalid YAML in {path}: {exc}") from exc

    if not raw or "venues" not in raw:
        raise ConfigError("Config must contain a 'venues' list.")

    venues = _parse_venues(raw["venues"])
    if not venues:
        raise ConfigError("Config must contain at least one venue.")

    defaults = raw.get("defaults", {})
    features = raw.get("features", {})
    output_cfg = raw.get("output", {})

    output_path = Path(output_override or output_cfg.get("path", "output/index.html"))

    config = Config(
        venues=venues,
        sort_by=defaults.get("sort_by", "date"),
        spotify_follow_highlight=features.get("spotify_follow_highlight", True),
        youtube_embeds=features.get("youtube_embeds", True),
        output_path=output_path,
        ticketmaster_api_key=os.getenv("TICKETMASTER_API_KEY", ""),
        seatgeek_client_id=os.getenv("SEATGEEK_CLIENT_ID", ""),
        spotify_client_id=os.getenv("SPOTIFY_CLIENT_ID", ""),
        spotify_client_secret=os.getenv("SPOTIFY_CLIENT_SECRET", ""),
        youtube_api_key=os.getenv("YOUTUBE_API_KEY", ""),
        dice_api_token=os.getenv("DICE_API_TOKEN", ""),
        verbose=verbose,
        no_enrich=no_enrich,
    )

    _log_api_key_status(config)
    return config


def _parse_venues(raw_venues: list[dict]) -> list[Venue]:
    """Parse venue entries from raw config data."""
    venues = []
    for entry in raw_venues:
        if not isinstance(entry, dict) or "name" not in entry:
            logger.warning("Skipping invalid venue entry: %s", entry)
            continue
        venues.append(
            Venue(
                name=entry["name"],
                ticketmaster_id=entry.get("ticketmaster_id"),
                seatgeek_id=entry.get("seatgeek_id"),
                scrape_url=entry.get("scrape_url"),
            )
        )
    return venues


def _log_api_key_status(config: Config) -> None:
    """Log which API keys are configured."""
    keys = {
        "Ticketmaster": config.ticketmaster_api_key,
        "SeatGeek": config.seatgeek_client_id,
        "Spotify": config.spotify_client_id,
        "YouTube": config.youtube_api_key,
        "DICE": config.dice_api_token,
    }
    for name, key in keys.items():
        if key and key != "your_key_here":
            logger.info("%s API key: configured", name)
        else:
            logger.warning("%s API key: not configured", name)
