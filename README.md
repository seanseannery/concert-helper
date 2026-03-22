# Concert Helper

A local CLI tool that aggregates upcoming concerts from curated Seattle-area venues, enriches listings with Spotify and YouTube music links, and renders a browsable static HTML page. No more manually looking up artists from venue email newsletters — preview unfamiliar acts, sort by date/genre/popularity, and filter by venue or followed artists, all from a single page.

## Quick Start

```bash
# Create a virtual environment and install dependencies
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Set up configuration
cp config.yaml.example config.yaml
cp .env.example .env

# Add your API keys to .env (see below)
# Edit config.yaml with your venues (see below)

# Run
python run.py
```

## API Keys

Concert Helper uses several external APIs. Add your keys to the `.env` file (never committed to git):

```
TICKETMASTER_API_KEY=your_key_here
SEATGEEK_CLIENT_ID=your_key_here
SPOTIFY_CLIENT_ID=your_key_here
SPOTIFY_CLIENT_SECRET=your_key_here
YOUTUBE_API_KEY=your_key_here
DICE_API_TOKEN=your_token_here
```

| Key | Where to get it | Required? |
|-----|----------------|-----------|
| `TICKETMASTER_API_KEY` | [Ticketmaster Developer Portal](https://developer.ticketmaster.com/) | Recommended (primary concert data source) |
| `SEATGEEK_CLIENT_ID` | [SeatGeek Platform](https://platform.seatgeek.com/) | Optional (failover source) |
| `DICE_API_TOKEN` | DICE partner dashboard (MIO) | Optional (failover source) |
| `SPOTIFY_CLIENT_ID` / `SPOTIFY_CLIENT_SECRET` | [Spotify Developer Dashboard](https://developer.spotify.com/dashboard) | Optional (enables artist metadata, top tracks, follow highlighting) |
| `YOUTUBE_API_KEY` | [Google Cloud Console](https://console.cloud.google.com/) (YouTube Data API v3) | Optional (enables music video embeds) |

The tool works with any subset of keys configured — missing services are skipped gracefully.

## Adding Venues

Edit `config.yaml` to add or remove venues. Each venue needs a display name and at least one source identifier:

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
```

**Finding Ticketmaster venue IDs:**

```bash
python run.py --lookup-venues "Crocodile Seattle"
```

This searches the Ticketmaster API and prints matching venue names and IDs.

**Source priority:** For each venue, data sources are tried in order: Ticketmaster, then SeatGeek, then web scraper. The first source that returns results wins.

## CLI Options

```
python run.py [OPTIONS]

--config PATH       Path to config.yaml (default: ./config.yaml)
--output PATH       Override output file path
--verbose           Enable DEBUG logging
--lookup-venues Q   Search Ticketmaster for venue IDs by name
--no-enrich         Skip music enrichment (faster, for testing)
--open              Open output in default browser after generation
```

You can also run as a module:

```bash
python -m concert_helper [OPTIONS]
```

## Output

The tool generates `output/index.html` — open it in any browser. The page supports:

- **Sorting** by date, genre, or popularity (Spotify followers)
- **Filtering** by genre, venue, or followed-on-Spotify status
- **Search** by artist name
- **Inline playback** of Spotify 30-second track previews
- **YouTube embeds** for top music videos
- **Followed-artist highlighting** for artists you follow on Spotify

## Spotify Follow Highlighting

To highlight artists you follow on Spotify, the tool needs a one-time OAuth authorization. After initial setup, a refresh token is stored locally in `.spotify_token.json` (gitignored) and reused automatically.

Set `features.spotify_follow_highlight: false` in `config.yaml` to disable this feature.
