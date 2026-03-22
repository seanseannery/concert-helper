# Concert Helper

Local CLI tool that aggregates upcoming concerts from curated Seattle-area venues, enriches listings with Spotify/YouTube music links, and renders a browsable static HTML page.

## Quick Start

```bash
# Set up venv (Python 3.11+)
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Configure venues and API keys
cp config.yaml.example config.yaml   # edit with your venue IDs
cp .env.example .env                 # add your API keys

# Run
python run.py
python run.py --open                 # run and open in browser
python run.py --no-enrich            # skip API enrichment (fast test)
python run.py --lookup-venues "Showbox"  # find Ticketmaster venue IDs
```

## Project Structure

- `run.py` — CLI entry point (`python run.py` or `python -m concert_helper`)
- `concert_helper/` — main package
  - `__init__.py` — exception hierarchy (`ConcertHelperError`, `SourceUnavailableError`, `EnrichmentError`, `ConfigError`)
  - `orchestrator.py` — top-level pipeline: fetch events → deduplicate artists → enrich → mark follows → render
  - `config.py` — loads `config.yaml` + `.env`, returns `Config` dataclass
  - `models.py` — dataclasses: `Venue`, `Artist`, `Track`, `Event`
  - `sources/` — concert data providers
    - `base.py` — `ConcertSource` ABC, `ConcertSourceChain` (failover logic), shared retry/backoff via `_api_request()`
    - `ticketmaster.py` — Ticketmaster Discovery API (includes `lookup_venues()` static method)
    - `seatgeek.py` — SeatGeek API (includes `lookup_venues()` static method)
    - `dice.py` — DICE.fm GraphQL API (bearer token auth, filters events by venue name match)
    - `scraper.py` — venue website scraper with `SCRAPER_REGISTRY` + `VenueParser` ABC
  - `enrichment/` — music metadata
    - `base.py` — `MusicEnricher` ABC
    - `spotify.py` — `SpotifyEnricher` (Client Credentials flow; fills genres, popularity, top_tracks, spotify_url, spotify_id)
    - `youtube.py` — `YouTubeEnricher` (fills youtube_embed_url; tracks quota exhaustion)
  - `follows/` — Spotify followed-artist detection
    - `spotify_follows.py` — `SpotifyFollowsClient` (Authorization Code flow, refresh token persisted in `.spotify_token.json`)
  - `rendering/` — Jinja2 HTML generation
    - `renderer.py` — `Renderer` class, serializes events to JSON for client-side JS
    - `templates/index.html.j2` — dark-themed HTML with sort/filter/search, audio previews, YouTube embeds
- `docs/PRD.md` — product requirements
- `docs/TDD.md` — technical design

## Architecture Notes

- **Pipeline flow:** Config → ConcertSourceChain (per venue, sequential) → deduplicate artists → enrich (ThreadPoolExecutor, max 5 workers) → mark followed → Renderer → `output/index.html`
- **Failover order:** Ticketmaster → SeatGeek → DICE → Scraper. Chain moves to next source on empty results or `SourceUnavailableError`.
- **Retry policy:** Exponential backoff (1s, 2s, 4s) on HTTP 429/500/502/503. Auth errors (401/403) fail immediately. 10s request timeout.
- **Concurrency:** Venue fetching is sequential (rate limit safety). Artist enrichment is parallel (ThreadPoolExecutor). Each enricher gets its own HTTP session.
- **Graceful degradation:** Every layer is optional. Missing API keys skip that service. Enrichment failures log and continue. Output is always generated, even if empty, with an error banner.
- **All client-side:** The HTML output has no server. Sorting, filtering, search, and audio playback are vanilla JS operating on an embedded JSON blob.

## Code Style

- Python 3.11+ (uses `X | Y` union syntax)
- Google Python Style Guide
- Type hints on all public methods
- All API layers implement abstract interfaces (`ConcertSource`, `MusicEnricher`)
- Failover handled by `ConcertSourceChain`, not individual sources
- Enrichers must never raise — they log warnings and return the artist unchanged

## Key APIs

- **Ticketmaster Discovery API** — primary concert data source (5 req/sec, 200ms delay between calls)
- **SeatGeek API** — secondary/failover concert data
- **Spotify Web API** — artist metadata, top tracks (Client Credentials), followed artists (Authorization Code with `user-follow-read` scope)
- **YouTube Data API v3** — music video embeds (100 units/search, 10K/day quota)
- **DICE.fm GraphQL API** — partner event data (bearer token, venue matched by name)

## Environment Variables (.env)

```
TICKETMASTER_API_KEY=
SEATGEEK_CLIENT_ID=
SPOTIFY_CLIENT_ID=
SPOTIFY_CLIENT_SECRET=
YOUTUBE_API_KEY=
DICE_API_TOKEN=
```
