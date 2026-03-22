# Concert Helper — Technical Design Document

**Version:** 1.0
**Date:** 2026-03-21
**Author:** Sam (with Claude)

---

## 1. System Overview

Concert Helper is a Python CLI application that aggregates concert listings
from multiple data sources, enriches them with music metadata, and renders
a static HTML page for browsing.

```
┌─────────────┐     ┌──────────────────┐     ┌───────────────┐     ┌──────────┐
│ config.yaml │────▶│  Orchestrator    │────▶│  Renderer     │────▶│ HTML     │
│ .env        │     │  (run.py)        │     │  (Jinja2)     │     │ output   │
└─────────────┘     └──────┬───────────┘     └───────────────┘     └──────────┘
                           │
              ┌────────────┼────────────┐
              ▼            ▼            ▼
        ┌──────────┐ ┌──────────┐ ┌──────────┐
        │ Concert  │ │ Music    │ │ Spotify  │
        │ Source   │ │ Enricher │ │ Follows  │
        │ Layer    │ │ Layer    │ │ Layer    │
        └──────────┘ └──────────┘ └──────────┘
```

---

## 2. Project Structure

```
concert-helper/
├── run.py                      # CLI entry point
├── config.yaml                 # User venue/preference configuration
├── .env                        # API keys (gitignored)
├── .gitignore
├── requirements.txt
├── docs/
│   ├── PRD.md
│   └── TDD.md
├── concert_helper/
│   ├── __init__.py
│   ├── __main__.py             # Allows `python -m concert_helper`
│   ├── orchestrator.py         # Top-level workflow coordinator
│   ├── config.py               # Config loading and validation
│   ├── models.py               # Data classes (Event, Artist, Venue)
│   ├── sources/
│   │   ├── __init__.py
│   │   ├── base.py             # Abstract ConcertSource interface
│   │   ├── ticketmaster.py     # Ticketmaster Discovery API
│   │   ├── seatgeek.py         # SeatGeek API
│   │   └── scraper.py          # Venue website scraper (per-venue)
│   ├── enrichment/
│   │   ├── __init__.py
│   │   ├── base.py             # Abstract MusicEnricher interface
│   │   ├── spotify.py          # Spotify Web API client
│   │   └── youtube.py          # YouTube Data API client
│   ├── follows/
│   │   ├── __init__.py
│   │   └── spotify_follows.py  # Spotify followed-artist retrieval
│   └── rendering/
│       ├── __init__.py
│       ├── renderer.py         # Jinja2 HTML generation
│       └── templates/
│           └── index.html.j2   # Main page template
└── output/
    └── index.html              # Generated output (gitignored)
```

---

## 3. Core Abstractions

### 3.1 Data Models (`models.py`)

All data flows through these dataclasses:

```python
@dataclass
class Venue:
    """A music venue."""
    name: str
    ticketmaster_id: str | None = None
    seatgeek_id: str | None = None
    scrape_url: str | None = None

@dataclass
class Artist:
    """An artist with optional enrichment data."""
    name: str
    genres: list[str] = field(default_factory=list)
    popularity: int = 0               # Spotify monthly listeners
    spotify_url: str | None = None
    top_tracks: list[Track] = field(default_factory=list)
    youtube_embed_url: str | None = None
    is_followed: bool = False          # User follows on Spotify

@dataclass
class Track:
    """A single track with playback info."""
    name: str
    preview_url: str | None = None     # 30s Spotify preview
    spotify_url: str | None = None

@dataclass
class Event:
    """A single concert/show."""
    artist: Artist
    venue: Venue
    date: datetime
    ticket_url: str | None = None
    data_source: str = ""              # Which source provided this
```

### 3.2 Concert Source Interface (`sources/base.py`)

All concert data providers implement this abstract interface:

```python
class ConcertSource(ABC):
    """Abstract interface for concert data providers."""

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
```

**Failover is handled by a `ConcertSourceChain`** — not by the individual
sources:

```python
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
        """Returns (events, source_name) for the first source that
        returns results."""
```

This design keeps each source implementation clean (single responsibility)
while centralizing failover logic.

### 3.3 Music Enricher Interface (`enrichment/base.py`)

```python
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
```

**Implementations:**
- `SpotifyEnricher` — fills genres, popularity, top_tracks, spotify_url.
- `YouTubeEnricher` — fills youtube_embed_url.

Both are called for every artist. Neither depends on the other, so they
can run concurrently.

---

## 4. Detailed Component Design

### 4.1 Orchestrator (`orchestrator.py`)

The orchestrator is the top-level workflow coordinator. It:

1. Loads config and initializes all components.
2. For each venue in the curated list, calls `ConcertSourceChain.get_events()`.
3. Deduplicates artists across venues.
4. For each unique artist, runs `SpotifyEnricher.enrich()` and
   `YouTubeEnricher.enrich()` (parallelized with `concurrent.futures`).
5. If Spotify follow highlighting is enabled, calls
   `SpotifyFollowsClient.get_followed_artist_ids()` and marks matching
   artists.
6. Passes the full event list to `Renderer.render()`.

```python
class Orchestrator:
    """Coordinates the full data pipeline from config to HTML output."""

    def __init__(self, config: Config) -> None:
        self._config = config
        self._source_chain = self._build_source_chain()
        self._enrichers = self._build_enrichers()
        self._follows_client = self._build_follows_client()
        self._renderer = Renderer(config)

    def run(self) -> Path:
        """Execute the full pipeline. Returns path to generated HTML."""
```

### 4.2 Ticketmaster Source (`sources/ticketmaster.py`)

- **Auth:** API key passed as `apikey` query parameter.
- **Venue lookup:** On first run (or when config changes), the user may
  need venue IDs. The tool provides a `--lookup-venues` CLI flag that
  searches Ticketmaster for venues by name and prints IDs.
- **Events endpoint:** `GET /discovery/v2/events.json?venueId={id}&classificationName=music&sort=date,asc`
- **Pagination:** Follows `_links.next` if present (unlikely for a single
  venue's upcoming shows).
- **Rate limiting:** 5 req/sec, 5000/day. The tool inserts a 200ms delay
  between calls.
- **Retry:** Exponential backoff on 429, max 3 attempts.

### 4.3 SeatGeek Source (`sources/seatgeek.py`)

- **Auth:** `client_id` query parameter.
- **Events endpoint:** `GET /2/events?venue.id={id}&type=concert&sort=datetime_utc.asc`
- **Mapping:** SeatGeek `performers[].name` maps to artist name.
- **Retry:** Same exponential backoff strategy as Ticketmaster.

### 4.4 Venue Scraper (`sources/scraper.py`)

- Each venue that needs scraping has a dedicated parser class registered
  in a `SCRAPER_REGISTRY` dict keyed by venue name.
- Parsers use `BeautifulSoup` to extract event data from the venue's
  events page.
- Scrapers are the lowest-priority source — only used when API sources
  fail or lack coverage for a venue.

```python
SCRAPER_REGISTRY: dict[str, type[VenueParser]] = {
    "Neumos": NeumosParser,
    # Add more as needed
}

class VenueParser(ABC):
    """Parses events from a specific venue's website."""

    @abstractmethod
    def parse(self, html: str) -> list[Event]:
        """Extract events from raw HTML."""
```

### 4.5 Spotify Enricher (`enrichment/spotify.py`)

- **Auth:** Client Credentials flow (no user auth needed for search/metadata).
- **Artist search:** `GET /v1/search?q={artist_name}&type=artist&limit=1`
- **Top tracks:** `GET /v1/artists/{id}/top-tracks?market=US`
- **Data extracted:** genres, followers count (popularity proxy),
  top 3 tracks with preview URLs, artist page URL.
- **Rate limiting:** Spotify allows ~30 req/sec. Comfortable with
  `concurrent.futures.ThreadPoolExecutor(max_workers=5)`.

### 4.6 YouTube Enricher (`enrichment/youtube.py`)

- **Auth:** API key.
- **Search:** `GET /youtube/v3/search?q={artist_name} official music video&type=video&maxResults=1&videoCategoryId=10`
- **Data extracted:** video ID, converted to embed URL
  `https://www.youtube.com/embed/{video_id}`.
- **Quota:** YouTube Data API has a 10,000 unit/day quota. Each search
  costs 100 units = 100 searches/day. Sufficient for ~100 unique artists
  per run.

### 4.7 Spotify Follows (`follows/spotify_follows.py`)

- **Auth:** Authorization Code flow (requires user OAuth consent) with
  scope `user-follow-read`.
- **Token persistence:** Refresh token stored in `.env` or a local
  `.spotify_token.json` (gitignored). Re-auth only needed when refresh
  token expires.
- **Endpoint:** `GET /v1/me/following?type=artist&limit=50` (paginated).
- **Matching:** Builds a set of followed artist Spotify IDs. During
  enrichment, if `SpotifyEnricher` resolves an artist's Spotify ID, it
  checks membership in this set and sets `artist.is_followed = True`.
- **Graceful degradation:** If OAuth is not configured or token is invalid,
  logs a warning and skips highlighting entirely.

```python
class SpotifyFollowsClient:
    """Retrieves the user's followed artists from Spotify."""

    def get_followed_artist_ids(self) -> set[str]:
        """Returns Spotify artist IDs the user follows.

        Returns an empty set (not an exception) if auth is unavailable.
        """
```

### 4.8 Renderer (`rendering/renderer.py`)

- Uses **Jinja2** to render a single `index.html` from a template.
- The template receives the full event list as a JSON blob embedded in a
  `<script>` tag for client-side sort/filter.
- **Sorting/filtering:** Vanilla JavaScript. No framework. The JS reads
  the embedded JSON, applies sort/filter state from dropdown controls,
  and re-renders the event cards via DOM manipulation.
- **Followed-artist highlighting:** Events where `artist.is_followed` is
  true get a CSS class (`followed-artist`) that applies a distinct visual
  treatment (colored left border + "Following" badge).
- **Embedded playback:**
  - YouTube: `<iframe>` embed (lazy-loaded with `loading="lazy"`).
  - Spotify: 30-second preview via `<audio>` element with Spotify preview
    URL, plus a "Open in Spotify" link.
- **Error banner:** If any data sources failed during the run, a summary
  banner at the top of the page lists them.

---

## 5. Configuration

### 5.1 `config.yaml`

```yaml
venues:
  - name: "The Crocodile"
    ticketmaster_id: "KovZpZAdIEkA"
    seatgeek_id: "3456"
  - name: "Neumos"
    seatgeek_id: "7890"
    scrape_url: "https://www.neumos.com/events"
  - name: "Showbox"
    ticketmaster_id: "KovZpZAFk61A"
  - name: "Tractor Tavern"
    ticketmaster_id: "KovZpZAE6deA"
  - name: "Neptune Theatre"
    ticketmaster_id: "KovZpZAEAadA"

defaults:
  sort_by: "date"  # date | genre | popularity

features:
  spotify_follow_highlight: true
  youtube_embeds: true

output:
  path: "output/index.html"
```

### 5.2 `.env`

```
TICKETMASTER_API_KEY=your_key_here
SEATGEEK_CLIENT_ID=your_key_here
SPOTIFY_CLIENT_ID=your_key_here
SPOTIFY_CLIENT_SECRET=your_key_here
YOUTUBE_API_KEY=your_key_here
```

---

## 6. Error Handling Strategy

### 6.1 Exception Hierarchy

```python
class ConcertHelperError(Exception):
    """Base exception for all concert-helper errors."""

class SourceUnavailableError(ConcertHelperError):
    """A concert data source could not be reached."""

class EnrichmentError(ConcertHelperError):
    """Music enrichment failed for an artist."""

class ConfigError(ConcertHelperError):
    """Configuration is invalid or missing."""
```

### 6.2 Error Flow

| Scenario | Behavior |
|----------|----------|
| API key missing | `ConfigError` at startup — fail fast with clear message |
| API returns 429 | Retry with exponential backoff (max 3), then `SourceUnavailableError` |
| API returns 401/403 | Log error naming the service, raise `SourceUnavailableError` |
| API timeout (10s) | Log, raise `SourceUnavailableError` |
| Scraper can't parse HTML | Log warning, return empty list |
| Spotify enrichment fails for one artist | Log warning, continue with partial data |
| YouTube quota exhausted | Log warning, skip remaining YouTube enrichment |
| Spotify follows auth fails | Log warning, disable highlighting for this run |
| All sources fail for a venue | Log error, venue appears in output with "No data available" |
| All sources fail for all venues | Log error, render page with error banner only |

### 6.3 Retry Policy

```python
@dataclass
class RetryPolicy:
    """Configures retry behavior for API calls."""
    max_attempts: int = 3
    base_delay_seconds: float = 1.0
    backoff_factor: float = 2.0
    retryable_status_codes: frozenset[int] = frozenset({429, 500, 502, 503})
```

Applied consistently across all API clients via a shared `api_request()`
utility method on the base classes.

---

## 7. Concurrency Model

- **Venue queries:** Sequential (one venue at a time) to stay well within
  rate limits. With ~10 venues and fast API responses, this is still
  under 30 seconds.
- **Artist enrichment:** Parallelized with `concurrent.futures.ThreadPoolExecutor`.
  Max 5 workers for Spotify, 3 for YouTube (to respect quota).
- **Thread safety:** Each enricher creates its own HTTP session
  (`requests.Session`). No shared mutable state.

---

## 8. Dependencies

```
requests>=2.31.0        # HTTP client
beautifulsoup4>=4.12.0  # HTML parsing for scrapers
jinja2>=3.1.0           # HTML template rendering
python-dotenv>=1.0.0    # .env file loading
pyyaml>=6.0             # Config file parsing
```

Python 3.11+ required (for modern type hint syntax).

---

## 9. CLI Interface

```
usage: python run.py [OPTIONS]

Options:
  --config PATH       Path to config.yaml (default: ./config.yaml)
  --output PATH       Override output file path
  --verbose           Enable DEBUG logging
  --lookup-venues     Interactive: search Ticketmaster for venue IDs
  --no-enrich         Skip music enrichment (faster, for testing)
  --open              Open output in default browser after generation
```

---

## 10. Future Considerations (Not in v1)

- **Caching layer:** Cache artist enrichment data locally (SQLite) to
  avoid redundant API calls across runs for the same artists.
- **Email parsing source:** Add a `ConcertSource` implementation that
  reads venue newsletter emails from a local mailbox.
- **Multi-city support:** Config already supports multiple venues; adding
  a city/region grouping is straightforward.
- **Notification system:** Alert when a followed artist has an upcoming
  show at a curated venue.
