import json
from datetime import UTC, datetime, timedelta

import httpx

from hackathon_tracker import discord
from hackathon_tracker.models import Hackathon, Listing
from hackathon_tracker.pipeline import Feed

NOW = datetime(2026, 12, 20, tzinfo=UTC)


def event(name, **kwargs):
    return Hackathon(id=f"devpost:{name}", source="devpost", title=name,
                     url=f"https://example.org/{name}", **kwargs)


def feed(*events):
    return Feed(generated_at=NOW, count=len(events), sources={}, hackathons=list(events))


def test_digest_skips_closed_and_previously_seen_cross_listings():
    old = event("old")
    cross_listed = event("duplicate", registration_open=True,
                         also_on=[Listing(source=old.source, url=old.url)])
    closed = event("closed", registration_deadline=NOW - timedelta(seconds=1))
    fresh = event("new", registration_deadline=NOW + timedelta(days=1))

    message = discord.digest(feed(cross_listed, closed, fresh), feed(old), NOW,
                             "https://tracker.example")

    assert message == (
        "**1 new listing with open registration**\n"
        f"- [new](<{fresh.url}>) · Register by <t:{int(fresh.registration_deadline.timestamp())}:f>"
        "\n\n[Browse the tracker](<https://tracker.example>)"
    )
    assert discord.digest(feed(old, closed), feed(old), NOW, "") is None


def test_digest_fits_discord_message_limit():
    events = [event(str(i), registration_open=True).model_copy(update={"title": "✅✨🌟" * 40})
              for i in range(40)]

    message = discord.digest(feed(*events), feed(), NOW, "https://tracker.example")

    assert "more." in message
    assert len(message.encode("utf-16-le")) // 2 <= 2000


def test_post_retries_without_ping_or_duplicate(monkeypatch):
    payloads = []
    delays = []

    def handle(request):
        assert str(request.url) == f"{discord.API}/channels/123/messages"
        assert request.headers["Authorization"] == "Bot test-token"
        payloads.append(json.loads(request.content))
        if len(payloads) == 1:
            return httpx.Response(429, headers={"Retry-After": "0.25"})
        if len(payloads) == 2:
            return httpx.Response(503)
        return httpx.Response(200)

    monkeypatch.setattr(discord.time, "sleep", delays.append)
    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        discord.post_message(client, "123", "test-token", "@everyone")

    assert delays == [0.25, 2]
    assert payloads[0] == payloads[1] == payloads[2]
    assert payloads[0]["allowed_mentions"] == {"parse": []}
    assert payloads[0]["enforce_nonce"] is True
    assert len(payloads[0]["nonce"]) == 25
