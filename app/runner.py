"""Runs every scraper once and saves what it finds in the database.

- YouTube: the channels listed in app/sources.yaml
- OpenAI and Anthropic: always the same sources, set inside their scrapers
Items already in the database are skipped, so running it twice doesn't create duplicates.

From the repo root (with the database running and its tables created):
    uv run python main.py               # last 24 hours
    uv run python main.py --hours 48    # a different look-back window
"""

from __future__ import annotations

import argparse
from collections.abc import Callable

from pydantic import BaseModel

from app.database.connection import SessionLocal
from app.database.repository import Repository
from app.scrapers.anthropic import AnthropicArticle, AnthropicScraper
from app.scrapers.openai import OpenAIArticle, OpenAIScraper
from app.scrapers.youtube import ChannelVideo, YouTubeScraper

DEFAULT_HOURS = 24  # how far back each run looks


class RunResult(BaseModel):
    """Everything one run found, per source, and how many of those were new to the database."""

    hours: float
    youtube: list[ChannelVideo]
    openai: list[OpenAIArticle]
    anthropic: list[AnthropicArticle]
    new: dict[str, int]  # e.g. {"youtube": 3, "openai": 0, "anthropic": 1}


def _safely(name: str, scrape: Callable[[], list]) -> list:
    """Runs one scraper; if it fails, reports it and returns nothing, so the others still run."""
    try:
        return scrape()
    except Exception as exc:
        print(f"[runner] {name} failed: {exc}")
        return []


def run(hours: float = DEFAULT_HOURS) -> RunResult:
    """Runs all scrapers for the last ``hours``, saves the results, and returns them."""

    def youtube() -> list[ChannelVideo]:
        with YouTubeScraper() as scraper:
            return scraper.fetch_recent_videos(hours=hours, with_transcripts=True)

    videos = _safely("YouTube", youtube)
    openai = _safely("OpenAI", lambda: OpenAIScraper().get_articles(hours=hours))
    anthropic = _safely("Anthropic", lambda: AnthropicScraper().get_articles(hours=hours))

    with SessionLocal() as session:
        repo = Repository(session)
        new = {
            "youtube": repo.save_youtube_videos(videos),
            "openai": repo.save_openai_articles(openai),
            "anthropic": repo.save_anthropic_articles(anthropic),
        }

    return RunResult(hours=hours, youtube=videos, openai=openai, anthropic=anthropic, new=new)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run all scrapers")
    parser.add_argument(
        "--hours", type=float, default=DEFAULT_HOURS,
        help=f"look-back window (default {DEFAULT_HOURS})",
    )
    args = parser.parse_args()

    result = run(hours=args.hours)
    print(f"\nLast {result.hours:g} hours:")
    for video in result.youtube:
        print(f"- YouTube   | {video.channel_name} | {video.title}\n  {video.url}")
    for article in result.openai:
        print(f"- OpenAI    | {article.title}\n  {article.url}")
    for article in result.anthropic:
        print(f"- Anthropic | {article.title}\n  {article.url}")
    print(
        f"\nFound: {len(result.youtube)} YouTube, {len(result.openai)} OpenAI, "
        f"{len(result.anthropic)} Anthropic"
    )
    print(
        f"New in the database: {result.new['youtube']} YouTube, {result.new['openai']} OpenAI, "
        f"{result.new['anthropic']} Anthropic"
    )
