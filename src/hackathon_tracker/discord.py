"""Send new listings to Discord through an installed bot."""

import re
import time
from datetime import datetime
from urllib.parse import quote, urlsplit
from uuid import uuid4

import httpx

from .models import Hackathon
from .pipeline import Feed
from .registration import is_open

API = "https://discord.com/api/v10"
MESSAGE_LIMIT = 2000


def _links(event: Hackathon) -> set[str]:
    return {event.url, *(listing.url for listing in event.also_on)}


def _line(event: Hackathon) -> str:
    title = " ".join(event.title.split())[:120]
    title = re.sub(r"([\\*_\x60~|\[\]<>])", r"\\\1", title)
    try:
        url = urlsplit(event.url)
        if url.scheme in {"https", "http"} and url.hostname:
            link = quote(event.url, safe=":/?&=%+#@!$'()*,-.;_~[]")
            if len(link) <= 300:
                title = f"[{title}](<{link}>)"
    except ValueError:
        pass
    if event.registration_deadline is not None:
        estimate = "~" if event.registration_inferred else ""
        title += f" · Register by {estimate}<t:{int(event.registration_deadline.timestamp())}:f>"
    return f"- {title}"


def digest(feed: Feed, previous: Feed, now: datetime, tracker_url: str) -> str | None:
    old_ids = {event.id for event in previous.hackathons}
    old_links = {url for event in previous.hackathons for url in _links(event)}
    new = [
        event for event in feed.hackathons
        if event.id not in old_ids and old_links.isdisjoint(_links(event))
        and is_open(event, now)
    ]
    if not new:
        return None

    count_label = "listing" if len(new) == 1 else "listings"
    content = f"**{len(new)} new {count_label} with open registration**"
    footer = f"\n\n[Browse the tracker](<{tracker_url}>)" if tracker_url else ""
    # Discord counts UTF-16 units. Leave room to report any omitted listings.
    footer_units = len(footer.encode("utf-16-le")) // 2
    line_limit = MESSAGE_LIMIT - footer_units - len(f"\n…and {len(new)} more.")
    for shown, event in enumerate(new, start=1):
        expanded = f"{content}\n{_line(event)}"
        if len(expanded.encode("utf-16-le")) // 2 > line_limit:
            content += f"\n…and {len(new) - shown + 1} more."
            break
        content = expanded
    return content + footer


def post_message(client: httpx.Client, channel_id: str, token: str, content: str) -> None:
    # Discord returns the existing message if a request with this nonce was accepted.
    payload = {
        "content": content,
        "allowed_mentions": {"parse": []},
        "flags": 4,  # SUPPRESS_EMBEDS
        "nonce": uuid4().hex[:25],
        "enforce_nonce": True,
    }
    for attempt in range(3):
        delay = 2 ** attempt
        try:
            response = client.post(
                f"{API}/channels/{channel_id}/messages",
                headers={"Authorization": f"Bot {token}"},
                json=payload,
            )
        except httpx.RequestError:
            error = "Discord request failed"
        else:
            if response.is_success:
                return
            error = f"Discord returned HTTP {response.status_code}"
            if response.status_code == 429:
                try:
                    delay = float(response.headers.get("Retry-After", delay))
                except ValueError:
                    pass
                if not 0 <= delay <= 30:
                    break
            elif not response.is_server_error:
                break
        if attempt < 2:
            time.sleep(delay)
    raise RuntimeError(error)
