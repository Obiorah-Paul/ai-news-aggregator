"""YouTube scraper: channel list -> channel IDs -> RSS feed -> recent videos -> transcripts.

YouTube's RSS feed only accepts a channel ID (``UC`` + 22 characters), for example
https://www.youtube.com/feeds/videos.xml?channel_id=UCXZCJLdBC09xxGZ6gcdrc6A
It returns the channel's 15 most recent uploads. People usually know a channel by its
handle (@OpenAI) or URL, so ``resolve_channel_id`` turns any of those into the ID.

Use it from code:
    with YouTubeScraper() as scraper:               # channels from sources.yaml
        videos = scraper.fetch_recent_videos(hours=24)
        text = scraper.get_transcript("8Goad9DKtM0").text

Or from the repo root:
    uv run python -m app.scrapers.youtube                       # last 24 hours
    uv run python -m app.scrapers.youtube --hours 168           # last 7 days
    uv run python -m app.scrapers.youtube --transcripts         # also fetch transcripts
    uv run python -m app.scrapers.youtube --video 8Goad9DKtM0   # one video's transcript
"""

from __future__ import annotations

import argparse
import calendar
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import feedparser
import httpx
import yaml
from pydantic import BaseModel
from youtube_transcript_api import YouTubeTranscriptApi, YouTubeTranscriptApiException
from youtube_transcript_api.formatters import TextFormatter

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


class Transcript(BaseModel):
    """A video's transcript as plain text, one caption line per line."""

    text: str


class ChannelVideo(BaseModel):
    """One video from a channel's RSS feed."""

    video_id: str
    title: str
    url: str
    channel_id: str
    channel_name: str
    published_at: datetime  # timezone-aware, UTC
    description: str
    transcript: Transcript | None = None  # filled only when transcripts are requested


def load_channels(path: Path = SOURCES_FILE) -> list[str]:
    """Reads the YouTube channel list from sources.yaml."""
    data = yaml.safe_load(path.read_text()) or {}
    return [entry["channel"] for entry in data.get("youtube", [])]


class YouTubeScraper:
    """Everything YouTube in one place: channels, recent videos and transcripts.

    Use it with ``with`` so the HTTP connection is closed afterwards.
    """

    def __init__(
        self, channels: list[str] | None = None, languages: tuple[str, ...] = ("en",)
    ) -> None:
        self.channels = channels if channels is not None else load_channels()
        self.languages = languages
        self._http = httpx.Client(
            headers=HEADERS, cookies=COOKIES, timeout=15.0, follow_redirects=True
        )
        self._transcripts = YouTubeTranscriptApi()

    def __enter__(self) -> YouTubeScraper:
        return self

    def __exit__(self, *exc_info) -> None:
        self.close()

    def close(self) -> None:
        self._http.close()

    def resolve_channel_id(self, channel: str) -> str:
        """Accepts a channel ID, an @handle, or a channel URL and returns the ``UC...`` ID."""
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

        response = self._http.get(url)
        response.raise_for_status()
        for pattern in PAGE_ID_PATTERNS:
            if match := pattern.search(response.text):
                return match.group(1)
        raise ValueError(f"Could not find a channel ID on {url}")

    def get_latest_videos(self, channel_id: str, hours: float = 24) -> list[ChannelVideo]:
        """Returns the channel's videos published within the last ``hours``, newest first."""
        response = self._http.get(FEED_URL.format(channel_id=channel_id))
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
                ChannelVideo(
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

    def get_transcript(self, video_id: str) -> Transcript:
        """Returns the video's transcript; ``.text`` holds one caption line per line.

        Raises a ``youtube_transcript_api`` error when there is no transcript
        (captions disabled, video unavailable, or YouTube blocking the request).
        """
        fetched = self._transcripts.fetch(video_id, languages=self.languages)
        return Transcript(text=TextFormatter().format_transcript(fetched))

    def fetch_recent_videos(
        self, hours: float = 24, with_transcripts: bool = False
    ) -> list[ChannelVideo]:
        """Runs the whole flow for every channel. One failing channel or video doesn't
        stop the rest: it's reported and skipped (a missing transcript stays None)."""
        videos: list[ChannelVideo] = []
        for channel in self.channels:
            try:
                channel_id = self.resolve_channel_id(channel)
                found = self.get_latest_videos(channel_id, hours=hours)
            except (httpx.HTTPError, ValueError) as exc:
                print(f"[youtube] skipping {channel}: {exc}")
                continue
            print(f"[youtube] {channel} ({channel_id}): {len(found)} new video(s)")
            videos.extend(found)

        if with_transcripts:
            for video in videos:
                try:
                    video.transcript = self.get_transcript(video.video_id)
                except YouTubeTranscriptApiException as exc:
                    print(f"[youtube] no transcript for {video.video_id}: {type(exc).__name__}")
        return videos


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Fetch recent videos from the YouTube channels in sources.yaml"
    )
    parser.add_argument("--hours", type=float, default=24, help="look-back window (default 24)")
    parser.add_argument("--transcripts", action="store_true", help="also fetch transcripts")
    parser.add_argument("--video", metavar="VIDEO_ID", help="print one video's transcript and exit")
    args = parser.parse_args()

    with YouTubeScraper() as scraper:
        if args.video:
            print(scraper.get_transcript(args.video).text)
            return

        videos = scraper.fetch_recent_videos(hours=args.hours, with_transcripts=args.transcripts)

    print(f"\n{len(videos)} video(s) in the last {args.hours:g} hours\n")
    for video in videos:
        print(f"- {video.published_at:%Y-%m-%d %H:%M} UTC | {video.channel_name} | {video.title}")
        print(f"  {video.url}")
        if args.transcripts:
            if video.transcript:
                text = video.transcript.text
                print(f"  transcript: {len(text.split())} words: {text[:150]!r}...")
            else:
                print("  transcript: not available")


if _name_ == "_main_":
    scraper = YouTubeScraper()
    transcripts: Transcript = scraper.get_transcript("8Goad9DKtM0")
    print(transcripts.text)
    channel_videos = List[ChannelVideo] = scraper.scrape_channel("UCXZCJLdBC09xxGZ6gcdrc6A", hours=24)
