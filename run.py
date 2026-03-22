#!/usr/bin/env python3
"""CLI entry point for Concert Helper."""

from __future__ import annotations

import argparse
import logging
import sys
import webbrowser

from concert_helper import ConfigError
from concert_helper.config import load_config
from concert_helper.orchestrator import Orchestrator
from concert_helper.sources.seatgeek import SeatGeekSource
from concert_helper.sources.ticketmaster import TicketmasterSource


def main() -> None:
    """Run Concert Helper."""
    parser = argparse.ArgumentParser(
        description="Aggregate concerts, enrich with music, render HTML.",
    )
    parser.add_argument(
        "--config",
        default="config.yaml",
        help="Path to config.yaml (default: ./config.yaml)",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="Override output file path",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable DEBUG logging",
    )
    parser.add_argument(
        "--lookup-venues",
        metavar="QUERY",
        help="Search Ticketmaster and SeatGeek for venue IDs by name",
    )
    parser.add_argument(
        "--no-enrich",
        action="store_true",
        help="Skip music enrichment (faster, for testing)",
    )
    parser.add_argument(
        "--open",
        action="store_true",
        help="Open output in default browser after generation",
    )
    args = parser.parse_args()

    # Set up logging
    log_level = logging.DEBUG if args.verbose else logging.INFO
    logging.basicConfig(
        level=log_level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )

    # Handle --lookup-venues
    if args.lookup_venues:
        _lookup_venues(args)
        return

    # Normal run
    try:
        config = load_config(
            config_path=args.config,
            output_override=args.output,
            verbose=args.verbose,
            no_enrich=args.no_enrich,
        )
    except ConfigError as exc:
        logging.error("Configuration error: %s", exc)
        sys.exit(1)

    orchestrator = Orchestrator(config)
    output_path = orchestrator.run()

    print(f"\nDone! Output written to: {output_path}")

    if args.open:
        webbrowser.open(f"file://{output_path.resolve()}")


def _lookup_venues(args: argparse.Namespace) -> None:
    """Search Ticketmaster and SeatGeek for venue IDs."""
    import os

    from dotenv import load_dotenv

    load_dotenv()
    query = args.lookup_venues
    found_any = False

    # Ticketmaster
    tm_key = os.getenv("TICKETMASTER_API_KEY", "")
    if tm_key and tm_key != "your_key_here":
        print(f"Searching Ticketmaster for: {query}\n")
        try:
            results = TicketmasterSource.lookup_venues(tm_key, query)
            if results:
                found_any = True
                for v in results:
                    print(f"  {v['name']}")
                    print(f"    ticketmaster_id: {v['id']}")
                    print(f"    Location: {v['city']}, {v['state']}")
                    print()
            else:
                print("  No Ticketmaster results.\n")
        except Exception as exc:
            print(f"  Ticketmaster error: {exc}\n")
    else:
        print("Ticketmaster: skipped (API key not configured)\n")

    # SeatGeek
    sg_id = os.getenv("SEATGEEK_CLIENT_ID", "")
    if sg_id and sg_id != "your_key_here":
        print(f"Searching SeatGeek for: {query}\n")
        try:
            results = SeatGeekSource.lookup_venues(sg_id, query)
            if results:
                found_any = True
                for v in results:
                    print(f"  {v['name']}")
                    print(f"    seatgeek_id: {v['id']}")
                    print(f"    Location: {v['city']}, {v['state']}")
                    print()
            else:
                print("  No SeatGeek results.\n")
        except Exception as exc:
            print(f"  SeatGeek error: {exc}\n")
    else:
        print("SeatGeek: skipped (client ID not configured)\n")

    if not found_any:
        print("No venues found. Check that at least one API key is set in .env.")


if __name__ == "__main__":
    main()
