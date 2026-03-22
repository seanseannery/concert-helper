"""Concert Helper — aggregate concerts, enrich with music, render HTML."""


class ConcertHelperError(Exception):
    """Base exception for all concert-helper errors."""


class SourceUnavailableError(ConcertHelperError):
    """A concert data source could not be reached."""


class EnrichmentError(ConcertHelperError):
    """Music enrichment failed for an artist."""


class ConfigError(ConcertHelperError):
    """Configuration is invalid or missing."""
