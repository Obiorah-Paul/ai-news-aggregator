"""YouTube scraper: channel list -> channel IDs -> RSS feed -> recent videos -> transcripts.

YouTube's RSS feed only accepts a channel ID (``UC`` + 22 characters), for example
https://www.youtube.com/feeds/videos.xml?channel_id=UCXZCJLdBC09xxGZ6gcdrc6A
It returns the channel's 15 most recent uploads. People usually know a channel by its
handle (@OpenAI) or URL, so ``resolve_channel_id`` turns any of those into the ID.

Try it from the repo root:
    uv run python -m app.scrapers.youtube                  # last 24 hours
    uv run python -m app.scrapers.youtube --hours 168      # last 7 days
    uv run python -m app.scrapers.youtube --transcripts    # also fetch transcripts
"""

from __future__ import annotations

import argparse
import calendar
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import feedparser
import httpx
import yaml
from youtube_transcript_api import YouTubeTranscriptApi, YouTubeTranscriptApiException

FEED_URL = "https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"
SOURCES_FILE = Path(__file__).resolve().parent.parent / "sources.yaml"

CHANNEL_ID_RE = re.compile(r"^UC[\w-]{22}$")
# The channel page contains its own ID in several places; the canonical link is the most stable.
PAGE_ID_PATTERNS = [
    re.compile(r'<link rel="canonical" href="https://www\.youtube\.com/channel/(UC[\w-]{22})"'),
    re.compile(r'"externalId":"(UC[\w-]{22})"'),
    re.compile(r'"channelId":"(UC[\w-]{22})"'),
]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}
# Skips the EU cookie-consent page, which would otherwise replace the channel page.
COOKIES = {"CONSENT": "YES+1", "SOCS": "CAI"}


@dataclass
class YouTubeVideo:
    video_id: str
    title: str
    url: str
    channel_id: str
    channel_name: str
    published_at: datetime  # timezone-aware, UTC
    description: str
    transcript: str | None = None


def make_client() -> httpx.Client:
    return httpx.Client(headers=HEADERS, cookies=COOKIES, timeout=15.0, follow_redirects=True)


def resolve_channel_id(channel: str, client: httpx.Client) -> str:
    """Accepts a channel ID, an @handle, or a channel URL and returns the ``UC...`` channel ID."""
    channel = channel.strip()
    if CHANNEL_ID_RE.match(channel):
        return channel

    if match := re.search(r"/channel/(UC[\w-]{22})", channel):
        return match.group(1)

    if channel.startswith("@"):
        url = f"https://www.youtube.com/{channel}"
    elif channel.startswith("http"):
        url = channel
    else:
        url = f"https://www.youtube.com/@{channel}"

    response = client.get(url)
    response.raise_for_status()
    for pattern in PAGE_ID_PATTERNS:
        if match := pattern.search(response.text):
            return match.group(1)
    raise ValueError(f"Could not find a channel ID on {url}")


def get_latest_videos(
    channel_id: str, client: httpx.Client, hours: float = 24
) -> list[YouTubeVideo]:
    """Returns the channel's videos published within the last ``hours``, newest first."""
    response = client.get(FEED_URL.format(channel_id=channel_id))
    response.raise_for_status()
    feed = feedparser.parse(response.content)

    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    channel_name = feed.feed.get("title", channel_id)
    videos = []
    for entry in feed.entries:
        if not entry.get("published_parsed"):
            continue
        # feedparser gives a UTC struct_time; timegm keeps it in UTC.
        published_at = datetime.fromtimestamp(
            calendar.timegm(entry.published_parsed), tz=timezone.utc
        )
        if published_at < cutoff:
            continue
        videos.append(
            YouTubeVideo(
                video_id=entry.yt_videoid,
                title=entry.title,
                url=entry.link,
                channel_id=channel_id,
                channel_name=channel_name,
                published_at=published_at,
                description=entry.get("summary", ""),  # from <media:description>
            )
        )
    return sorted(videos, key=lambda v: v.published_at, reverse=True)


def get_transcript(video_id: str, languages: tuple[str, ...] = ("en",)) -> str | None:
    """Returns the video's transcript as plain text, or None when it isn't available.

    Transcripts can be missing (disabled, not yet generated for a fresh upload, live
    streams), and YouTube often blocks transcript requests from cloud IPs, so callers
    must treat None as normal and fall back to the description.
    """
    try:
        fetched = YouTubeTranscriptApi().fetch(video_id, languages=languages)
    except YouTubeTranscriptApiException as exc:
        print(f"[youtube] no transcript for {video_id}: {type(exc).__name__}")
        return None
    return " ".join(snippet.text.replace("\n", " ") for snippet in fetched)


def load_channels(path: Path = SOURCES_FILE) -> list[str]:
    data = yaml.safe_load(path.read_text()) or {}
    return [entry["channel"] for entry in data.get("youtube", [])]


def fetch_recent_videos(
    channels: list[str], hours: float = 24, with_transcripts: bool = False
) -> list[YouTubeVideo]:
    """Runs the whole flow for every channel. One failing channel doesn't stop the rest."""
    videos: list[YouTubeVideo] = []
    with make_client() as client:
        for channel in channels:
            try:
                channel_id = resolve_channel_id(channel, client)
                found = get_latest_videos(channel_id, client, hours=hours)
            except (httpx.HTTPError, ValueError) as exc:
                print(f"[youtube] skipping {channel}: {exc}")
                continue
            print(f"[youtube] {channel} ({channel_id}): {len(found)} new video(s)")
            videos.extend(found)

    if with_transcripts:
        for video in videos:
            video.transcript = get_transcript(video.video_id)
    return videos


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Fetch recent videos from the YouTube channels in sources.yaml"
    )
    parser.add_argument("--hours", type=float, default=24, help="look-back window (default 24)")
    parser.add_argument("--transcripts", action="store_true", help="also fetch transcripts")
    args = parser.parse_args()

    videos = fetch_recent_videos(
        load_channels(), hours=args.hours, with_transcripts=args.transcripts
    )
    print(f"\n{len(videos)} video(s) in the last {args.hours:g} hours\n")
    for video in videos:
        print(f"- {video.published_at:%Y-%m-%d %H:%M} UTC | {video.channel_name} | {video.title}")
        print(f"  {video.url}")
        if args.transcripts:
            if video.transcript:
                words = len(video.transcript.split())
                print(f"  transcript: {words} words: {video.transcript[:150]}...")
            else:
                print("  transcript: not available")


if __name__ == "__main__":
    main()


if __name__ == "__main__":
    with make_client() as client:
        get_latest_videos(channel_id="UCXZCJLdBC09xxGZ6gcdrc6A", client=client, hours=200)