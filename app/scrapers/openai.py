"""OpenAI scraper: reads the openai.com/news RSS feed and returns recent articles.

The feed holds every post (1,400+) with a title, link, publish date, a one-line
description and sometimes a category tag. It does NOT contain the article body.

Use it from code:
    scraper = OpenAIScraper()
    articles = scraper.get_articles(hours=24)
    markdown = scraper.get_article_markdown(articles[0].url)

Or from the repo root:
    uv run python -m app.scrapers.openai              # last 24 hours
    uv run python -m app.scrapers.openai --hours 168  # last 7 days
    uv run python -m app.scrapers.openai --url https://openai.com/index/enterprise-ai-in-2027
"""

from __future__ import annotations

import argparse
import calendar
from datetime import datetime, timedelta, timezone

import feedparser
import httpx
from docling.document_converter import DocumentConverter
from pydantic import BaseModel

FEED_URL = "https://openai.com/news/rss.xml"


class OpenAIArticle(BaseModel):
    """One post from the OpenAI news feed."""

    title: str
    url: str
    description: str
    published_at: datetime  # timezone-aware, UTC
    category: str | None = None  # e.g. "Product", "Company"; some posts have none


class OpenAIScraper:
    def __init__(self) -> None:
        self._converter = DocumentConverter()

    def get_article_markdown(self, url: str) -> str:
        """Downloads the page at ``url`` and returns its content as Markdown."""
        return self._converter.convert(url).document.export_to_markdown()

    def get_articles(self, hours: float = 24) -> list[OpenAIArticle]:
        """Returns the articles published within the last ``hours``, newest first."""
        response = httpx.get(
            FEED_URL, headers={"User-Agent": "Mozilla/5.0"}, timeout=20, follow_redirects=True
        )
        response.raise_for_status()
        feed = feedparser.parse(response.content)

        cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
        articles = []
        for entry in feed.entries:
            published_at = datetime.fromtimestamp(
                calendar.timegm(entry.published_parsed), tz=timezone.utc
            )
            if published_at < cutoff:
                continue
            tags = entry.get("tags") or []
            articles.append(
                OpenAIArticle(
                    title=entry.title,
                    url=entry.link,
                    description=entry.get("summary", ""),
                    published_at=published_at,
                    category=tags[0].term if tags else None,
                )
            )
        return sorted(articles, key=lambda a: a.published_at, reverse=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch recent posts from openai.com/news")
    parser.add_argument("--hours", type=float, default=24, help="look-back window (default 24)")
    parser.add_argument("--url", help="print one article's content as Markdown and exit")
    args = parser.parse_args()

    scraper = OpenAIScraper()
    if args.url:
        print(scraper.get_article_markdown(args.url))
        return

    articles = scraper.get_articles(hours=args.hours)
    print(f"{len(articles)} article(s) in the last {args.hours:g} hours\n")
    for article in articles:
        print(f"- {article.published_at:%Y-%m-%d %H:%M} UTC | {article.category or '-'} | {article.title}")
        print(f"  {article.url}")


if __name__ == "__main__":
    main()