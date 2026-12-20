# Hackathon Tracker

One page for every open and upcoming hackathon (and ML competition), so you don't have to
check a dozen sites.

## Quick start

```sh
./launch
```

That's it. On first run it installs dependencies, fetches every source (about 30 seconds),
starts the site at http://127.0.0.1:8000 and opens your browser. While it runs it refreshes the
data every 6 hours; if the data is already older than that when you start it, it refreshes in the
background and you just reload the page. Needs [uv](https://docs.astral.sh/uv/).

Options pass straight through: `./launch --port 9000`, `./launch --no-open`,
`./launch --no-fetch`, `./launch --host 0.0.0.0` (open it from your phone on the same network).

`./launch --metro delhi` opens straight on in-person and hybrid events in Delhi NCR (Delhi,
Gurugram, Noida, Greater Noida, Ghaziabad, Faridabad). The same view is the "In person in Delhi
NCR" quick link on the page, and the "Near" filter covers Bengaluru, Mumbai, Hyderabad, Pune,
Chennai, SF Bay Area, New York and London too. Metro aliases live in
`src/hackathon_tracker/places.py`.

Listings are pulled from public data on:

| Source | How | Strong on |
| --- | --- | --- |
| Devpost | JSON API | Corporate hackathons (OpenAI, Amazon, Google…), online events |
| MLH | Embedded page JSON | Student hackathons, North America and Europe |
| Devfolio | Search API | India, web3 |
| Unstop | Public search API | Indian college hackathons |
| HackerEarth | Events feed | Online hackathons |
| Cerebral Valley | JSON-LD | AI lab hackathons (Anthropic, OpenAI, DeepMind) |
| lablab.ai | Next.js payload | Online AI hackathons (AMD, IBM, Meta…) |
| lu.ma | Discover search around 22 tech hubs | In-person AI and startup hackathons (incl. lab-run ones) |
| ETHGlobal | Next.js payload | Ethereum hackathons |
| DoraHacks | JSON API behind the site | Web3 and AI hackathons |
| TAIKAI | Next.js Apollo cache | European hackathons and innovation challenges |
| Hack Club | JSON API | High school hackathons |
| Kaggle | Site's own listing endpoint (no API key) | ML competitions, lab-sponsored ones (Google DeepMind…) |
| Zindi | JSON API | African data science competitions |

Kaggle and Zindi entries are tagged as ML competitions and can be filtered by Type.

No source uses an AI API; everything is plain HTTP plus parsing.

## Tracking your hackathons

Every listing has a **☆ Track** menu: Interested, Registered, Submitted, Done or Not going.
"My hackathons" groups what you track by stage, with a notes box per event (team, idea,
repo), a result for Done (won, placed, no prize), the next step ("Register by…", "Starts in 3
days", "Running: submit by…"), and a button that exports all tracked dates, plus "Register by"
reminders, as one calendar file.

- Tracking is saved in your browser (localStorage); there's no account. Use **Export** for a
  backup or to move to another browser, and **Import** to merge a file back in (for the same
  event, the newer edit wins). Open tabs stay in sync.
- Each tracked entry keeps a copy of the listing, so it stays in your list after the event
  ends and drops out of the feed (shown as "No longer listed").
- Not going hides an event from All listings. Anything else you track stays visible there even
  after its registration closes.

## Registration status

Listings whose registration has closed are hidden by default ("Show closed registration"
brings them back). `registration.py` decides the last moment a newcomer can join, in this
order: the site's own deadline, then the site's open/closed flag, then the site's known
policy, then a fallback (online events and ML competitions until the end, in-person ones until
the start). Estimated dates show with a "~"; notes such as "Waitlist", "Application required"
or eligibility limits appear as tags. The check runs again in the browser, so a feed a few
hours old still hides events that closed since.

What each site was checked to do (October 2026, from help pages, live data and the sites'
own frontend code):

| Site | Joining a running event | Deadline / status used |
| --- | --- | --- |
| Devpost | Yes, online and in person, while submissions are open | submission period end |
| Kaggle | Yes, until the entry deadline | `prohibitNewEntrantsExplicitDeadline`, else final deadline |
| Zindi | Yes | `entries_close_at`, else `submissions_closed_at` (30 min before end); "Who can compete" from the rules |
| DoraHacks | Yes, register button is live from start to end | `timeline_end`; "opens" note before `timeline_start` |
| lablab.ai | Yes for the online track (approval may apply) | `signupActive` plus end date |
| HackerEarth | Usually yes, but some close applications early | "Applications Close" from the event page, else end (estimated) |
| Devfolio | Per event | `reg_ends_at` |
| Unstop | No, after registration closes | `regnRequirements.end_regn_dt`, `regn_open` |
| ETHGlobal | No; apply, get accepted, then stake | earlier of `signupDeadline` and the page's "Deadline to Apply"; `enableHackerApplications` |
| TAIKAI | No; registration window set per challenge | `endParticipantRegistrationDate` from the challenge page; "Selection required" for SELECTED |
| Cerebral Valley | No; most need an approved application | event page `registrationClosed`, `capacity.isFull`, `approvalRequired`; remote events without approval stay open |
| lu.ma | Online: yes (registration stays open by default). In person: until the start (estimated) | `registration_availability` (open, waitlist, sold-out, coming-soon), `hide_rsvp` |
| MLH | No; each event runs its own capacity-limited application | start (estimated) |
| Hack Club | Online: until the end. In person: until the start (both estimated) | none in data |

Events listed on more than one site are merged into one entry. Well-known companies are
detected from titles, organizers and descriptions, so you can filter for, say, every
Anthropic or OpenAI event.

## How it works

```
sources/*.py  →  normalize to Hackathon  →  drop past events  →  tag sponsors  →  merge duplicates  →  web/data/hackathons.json
```

- Each source module has a pure `parse()` (tested against saved responses in
  `tests/fixtures/`) and a `fetch()` that does the network calls.
- If a source fails or returns nothing, the previous run's listings for it are kept and
  it is marked stale in the feed's `sources` health block.
- `first_seen` is carried between runs to power the "New" badge.
- The site in `web/` is static HTML/CSS/JS that filters the JSON in the browser. Filters are
  kept in the URL, so filtered views can be shared or bookmarked.

## Other commands

```sh
uv run hackathon-tracker fetch                     # all sources → web/data/hackathons.json
uv run hackathon-tracker fetch --only devpost,mlh  # refresh some, keep the rest
uv run hackathon-tracker sources                   # list source names
uv run hackathon-tracker -v fetch                  # show tracebacks for failing sources
uv run pytest
```

## Deploy

`.github/workflows/update.yml` runs every 6 hours: tests, fetch, commit the refreshed JSON,
and publish `web/` to GitHub Pages. Enable Pages with source "GitHub Actions" in the repo
settings. If Pages deployment fails, the workflow retries it twice using the same artifact.

### Discord notifications

The workflow can post a single digest of listings with open registration that appeared since
the last refresh. The bot uses Discord's HTTP API and runs from GitHub Actions.

1. Install your bot in the Discord server and give it **View Channel** and **Send Messages**
   in the destination channel. You can manage the bot in the
   [Discord Developer Portal](https://discord.com/developers/applications).
2. In GitHub, open **Settings → Secrets and variables → Actions**. Add the bot token as
   the repository secret `DISCORD_BOT_TOKEN`. Add the numeric channel ID as the repository
   variable `DISCORD_CHANNEL_ID`. In Discord, enable **Developer Mode**, then right-click
   the channel and choose **Copy Channel ID**.
3. In **Actions → Update hackathons → Run workflow**, select `main` and enable
   **Send a Discord bot connection test** to post one test message.

Scheduled digests skip runs with no new open listings. Delivery errors appear as warnings
in the workflow. If Discord is still unavailable after retries, that digest is skipped.

## Adding a source

1. Save a trimmed real response to `tests/fixtures/`.
2. Write `src/hackathon_tracker/sources/<name>.py` with `NAME`, `parse()` and `fetch()`.
3. Register it in `sources/__init__.py` and give it a place in `dedupe.SOURCE_PRIORITY`.
4. Add a test in `tests/test_sources.py`.
