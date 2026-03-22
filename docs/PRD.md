# Concert Helper — Product Requirements Document

**Version:** 1.0
**Date:** 2026-03-21
**Author:** Sam (with Claude)

---

## 1. Overview

Concert Helper is a locally-run desktop tool that aggregates upcoming shows
from a user-curated list of Seattle-area music venues, enriches each listing
with playable music (Spotify and YouTube), and presents everything in a
browsable, sortable HTML page. The goal is to eliminate the manual
artist-lookup step that comes with reading venue email newsletters.

---

## 2. User Persona

A Seattle-area concertgoer who subscribes to venue email lists and attends
shows regularly. They want to quickly preview unfamiliar artists and
prioritize shows by date, genre, or popularity — without leaving a single
page.

---

## 3. Functional Requirements

### FR-1: Curated Venue List

- The user maintains a YAML configuration file listing venues they care about.
- Each venue entry includes a display name and optional identifiers for each
  data source (Ticketmaster venue ID, SeatGeek venue ID, scrape URL).
- Adding or removing a venue requires only editing this file — no code changes.

### FR-2: Concert Data Aggregation

- The tool queries configured data sources for upcoming events at each
  curated venue.
- For each event, the tool captures: artist name, date/time, venue name,
  and ticket link.
- Data sources are queried in priority order with automatic failover
  (see FR-6).

### FR-3: Artist Music Enrichment

- For each unique artist found, the tool retrieves:
  - **Spotify:** artist genres, monthly listener count (popularity proxy),
    top tracks with 30-second preview URLs, and a link to the artist's
    Spotify page.
  - **YouTube:** an embeddable link to the artist's top music video.
- Enrichment failures for a single artist must not block other artists.

### FR-4: Spotify Followed-Artist Highlighting

- The tool authenticates with the user's Spotify account (OAuth) and
  retrieves the list of artists the user follows.
- Any artist in the concert listings that the user follows on Spotify is
  visually highlighted in the output (e.g., distinct background color,
  badge, or border).
- If Spotify auth is unavailable or the user opts out, the page renders
  normally without highlighting — this feature degrades gracefully.

### FR-5: Sortable and Filterable HTML Output

- The tool generates a static HTML page (`index.html`) that the user opens
  in any browser.
- **Sorting options:**
  - By date (ascending — default)
  - By genre (alphabetical)
  - By popularity (Spotify monthly listeners, descending)
- **Filtering options:**
  - By genre (multi-select)
  - By venue (multi-select)
  - By "followed on Spotify" (toggle)
- Sorting and filtering happen client-side (JavaScript) with no server.

### FR-6: Data Source Failover

- Concert data sources are tried in priority order:
  1. Ticketmaster Discovery API
  2. SeatGeek API
  3. Direct venue website scraper (per-venue, if configured)
- If the primary source fails or returns no results for a venue, the next
  source is tried automatically.
- The output page indicates which source provided data for each venue.

### FR-7: On-Demand Execution

- The tool runs as a CLI command: `python -m concert_helper` or
  `python run.py`.
- It fetches fresh data on each run and overwrites the previous output.
- The user manages scheduling (cron/launchd) externally if desired.

### FR-8: Configuration

- All user configuration lives in a single `config.yaml` file:
  - Venue list with source identifiers
  - Default sort order
  - Genre filter presets (optional)
  - Feature flags (enable/disable Spotify follow highlighting,
    enable/disable YouTube embeds)
- API keys live in a `.env` file (gitignored).

---

## 4. Non-Functional Requirements

### NFR-1: Error Handling — API Failures

- **Rate limiting (HTTP 429):** Back off with exponential retry (max 3
  attempts), then skip the source and fall through to the next.
- **Authentication errors (HTTP 401/403):** Log a clear message naming
  the service and suggesting the user check their API key. Do not retry.
- **Timeout:** Each API call has a 10-second timeout. On timeout, log and
  fall through to the next source.
- **Unexpected errors:** Catch broadly, log the exception with full
  traceback, and continue processing remaining venues/artists.

### NFR-2: Error Handling — Scraper Failures

- If a venue scraper fails (page structure changed, connection error), log
  a warning identifying the venue and continue with other venues.
- Scrapers must not raise unhandled exceptions to the caller.

### NFR-3: Error Handling — Enrichment Failures

- If Spotify or YouTube enrichment fails for an artist, the artist still
  appears in the output with available data. Missing fields show
  "Unavailable" rather than blank space.
- Spotify followed-artist lookup failure degrades to no highlighting
  (not a crash).

### NFR-4: Partial Results

- The tool always produces output, even if some sources fail. An event
  page with partial data is better than no page at all.
- A summary banner at the top of the output page reports any data source
  errors encountered during the run.

### NFR-5: Performance

- A full run for 10 venues should complete in under 2 minutes under
  normal conditions.
- API calls for independent venues/artists should be parallelized where
  rate limits allow.

### NFR-6: Logging

- All operations log to stdout with timestamps and severity levels
  (INFO, WARNING, ERROR).
- DEBUG level is available via a `--verbose` flag.

### NFR-7: Security

- API keys and OAuth tokens are stored in `.env` (gitignored) and never
  written to output files.
- The generated HTML contains no secrets — only public artist data and
  embed URLs.

### NFR-8: Code Quality

- Python code follows the Google Python Style Guide.
- Proper encapsulation and object orientation (see Technical Design
  Document).
- Type hints on all public methods.

---

## 5. Out of Scope (v1)

- Mobile app or hosted web service.
- Ticket purchasing integration.
- Notifications or alerts for new shows.
- Automatic venue discovery (user curates manually).
- Historical show tracking.
- Multi-city support (Seattle only for now, but architecture should not
  preclude it).
