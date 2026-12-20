import argparse
import logging
import os
import re
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urlencode

import httpx

from .discord import digest, post_message
from .pipeline import build_feed, load_previous, write_feed
from .places import METRO_ALIASES, resolve
from .sources import SOURCES

ROOT = Path(__file__).resolve().parents[2]
WEB_DIR = ROOT / "web"
DEFAULT_OUT = WEB_DIR / "data" / "hackathons.json"


def _fetch(args, parser) -> int:
    sources = SOURCES
    if args.only:
        names = [n.strip() for n in args.only.split(",")]
        unknown = [n for n in names if n not in SOURCES]
        if unknown:
            parser.error(f"unknown source(s): {', '.join(unknown)}")
        sources = {n: SOURCES[n] for n in names}

    feed = build_feed(sources, previous=load_previous(args.out), carry_over=bool(args.only))
    write_feed(feed, args.out)

    for name, h in feed.sources.items():
        status = "ok" if h.ok else ("STALE" if h.stale else "FAIL")
        print(f"{name:15} {status:6} {h.count:4}  {h.seconds:5.1f}s  {h.error or ''}")
    print(f"{feed.count} hackathons written to {args.out}")
    return 0 if any(h.ok for h in feed.sources.values()) else 1


def _notify_discord(args, parser) -> int:
    token = os.environ.get("DISCORD_BOT_TOKEN", "").strip()
    channel_id = os.environ.get("DISCORD_CHANNEL_ID", "").strip()
    if not token and not channel_id and not args.test:
        print("Discord notification skipped. Bot credentials are unset.")
        return 0
    if not token or not re.fullmatch(r"[0-9]{1,20}", channel_id):
        parser.error("set DISCORD_BOT_TOKEN and a numeric DISCORD_CHANNEL_ID")

    if args.test:
        content = "Hackathon Tracker is connected to this channel."
    else:
        if args.previous is None:
            parser.error("notify-discord requires --previous or --test")
        if len(args.tracker_url) > 300:
            parser.error("--tracker-url must be at most 300 characters")
        feed = load_previous(args.feed)
        previous = load_previous(args.previous)
        if feed is None or previous is None:
            parser.error("notify-discord requires readable current and previous feeds")
        content = digest(feed, previous, datetime.now(UTC), args.tracker_url)
        if content is None:
            print("No new listings with open registration.")
            return 0

    try:
        with httpx.Client(timeout=10) as client:
            post_message(client, channel_id, token, content)
    except RuntimeError as exc:
        print(exc, file=sys.stderr)
        return 1
    print("Discord message delivered.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="hackathon-tracker",
                                     description="Aggregate hackathon listings into one feed.")
    parser.add_argument("-v", "--verbose", action="store_true", help="show tracebacks")
    sub = parser.add_subparsers(dest="command", required=True)

    fetch = sub.add_parser("fetch", help="fetch all sources and write the JSON feed")
    fetch.add_argument("--out", type=Path, default=DEFAULT_OUT)
    fetch.add_argument("--only", help="comma-separated source names, e.g. devpost,mlh")

    notify = sub.add_parser("notify-discord", help="send a new-listings digest to Discord")
    notify.add_argument("--feed", type=Path, default=DEFAULT_OUT)
    notify.add_argument("--previous", type=Path, help="feed before the refresh")
    notify.add_argument("--tracker-url", default="", help="link to the tracker in the digest")
    notify.add_argument("--test", action="store_true", help="send a connection test message")

    serve = sub.add_parser("serve", help="refresh data if old, run the site, open the browser")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--host", default="127.0.0.1",
                       help="use 0.0.0.0 to reach it from other devices on your network")
    serve.add_argument("--no-open", action="store_true", help="don't open a browser")
    serve.add_argument("--no-fetch", action="store_true", help="serve existing data only")
    serve.add_argument("--max-age", type=float, default=6,
                       help="refresh when data is older than this many hours (default 6)")
    serve.add_argument("--metro", metavar="CITY",
                       help="open on in-person events near a city, e.g. --metro delhi "
                            f"(known: {', '.join(METRO_ALIASES)})")

    sub.add_parser("sources", help="list available sources")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.WARNING,
                        format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)

    if args.command == "sources":
        print("\n".join(SOURCES))
        return 0
    if args.command == "notify-discord":
        return _notify_discord(args, parser)
    if args.command == "serve":
        query = ""
        if args.metro:
            metro = resolve(args.metro)
            if metro is None:
                parser.error(f"unknown city {args.metro!r}; known: {', '.join(METRO_ALIASES)}")
            query = urlencode({"metro": metro, "mode": "onsite"})
        from .serve import serve as run_server
        run_server(WEB_DIR, DEFAULT_OUT, host=args.host, port=args.port,
                   open_browser=not args.no_open, max_age=timedelta(hours=args.max_age),
                   fetch=not args.no_fetch, start_query=query)
        return 0
    return _fetch(args, parser)


if __name__ == "__main__":
    sys.exit(main())
