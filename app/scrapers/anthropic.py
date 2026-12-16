"""Anthropic scraper: Anthropic's News, Engineering and Research posts, from two sources.

Anthropic has no official RSS feed, so every run reads two sources side by side and merges them:
  - "feed":    the community-made feeds from https://github.com/Olshansk/rss-feeds
  - "website": the anthropic.com/news, /engineering and /research pages themselves
If one source fails the other still works; if both fail it raises an error. A recent post
that only the website found means the feed is behind, and is reported.

Both sources give a day but no time, so posts are stamped midnight UTC.

Use it from code:
    scraper = AnthropicScraper()
    articles = scraper.get_articles(hours=24)
    markdown = scraper.get_article_markdown(articles[0].url)

Or from the repo root:
    uv run python -m app.scrapers.anthropic              # today and yesterday
    uv run python -m app.scrapers.anthropic --hours 168  # last 7 days
    uv run python -m app.scrapers.anthropic --url https://www.anthropic.com/news/risk-report-updates
"""

from __future__ import annotations

import argparse
import calendar
from datetime import datetime, timedelta, timezone
from urllib.parse import urljoin, urlsplit

import feedparser
import httpx
from bs4 import BeautifulSoup
from docling.datamodel.base_models import InputFormat
from docling.document_converter import DocumentConverter
from docling_core.types.doc import ContentLayer
from pydantic import BaseModel

SITE = "https://www.anthropic.com"
FEED_BASE = "https://raw.githubusercontent.com/Olshansk/rss-feeds/main/feeds"
FEEDS = {
    "News": f"{FEED_BASE}/feed_anthropic_news.xml",
    "Engineering": f"{FEED_BASE}/feed_anthropic_engineering.xml",
    "Research": f"{FEED_BASE}/feed_anthropic_research.xml",
}
PAGES = {
    "News": f"{SITE}/news",
    "Engineering": f"{SITE}/engineering",
    "Research": f"{SITE}/research",
}
HEADERS = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Chrome/124.0 Safari/537.36"}


class AnthropicArticle(BaseModel):
    """One Anthropic post."""

    title: str
    url: str
    description: str = ""  # one line; the website doesn't always have one
    published_at: datetime  # timezone-aware, UTC; always midnight (no source gives a time)
    category: str  # "News", "Engineering" or "Research"
    found_by: list[str]  # "feed", "website", or both


def clean_url(href: str) -> str:
    """Makes the same post's URL identical whichever source it came from:
    absolute, https, www.anthropic.com, no ?query, #fragment or trailing slash."""
    parts = urlsplit(urljoin(SITE, href))
    host = parts.netloc.lower()
    if host == "anthropic.com":
        host = "www.anthropic.com"
    return f"https://{host}{parts.path.rstrip('/')}"


def is_anthropic(url: str) -> bool:
    host = urlsplit(url).netloc
    return host == "anthropic.com" or host.endswith(".anthropic.com")


class AnthropicScraper:
    def __init__(self) -> None:
        self._converter = DocumentConverter()

    def get_article_markdown(self, url: str) -> str:
        """Downloads the post at ``url`` and returns its text as Markdown.

        Only the page's <article> is converted, which leaves out the site menu and footer.
        Docling files text before the first heading under "furniture", which on these pages
        is the title and introduction, so that layer is included too.
        """
        article = BeautifulSoup(self._get(url), "html.parser").find("article")
        if article is None:
            raise ValueError(f"no <article> found on {url}")
        document = self._converter.convert_string(str(article), format=InputFormat.HTML).document
        return document.export_to_markdown(
            included_content_layers={ContentLayer.BODY, ContentLayer.FURNITURE}
        )

    def get_articles(self, hours: float = 24) -> list[AnthropicArticle]:
        """Returns posts published within the last ``hours``, newest first.

        Counted in whole days (sources give no time): hours=24 means today and yesterday.
        """
        cutoff = (datetime.now(timezone.utc) - timedelta(hours=hours)).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        articles: dict[str, AnthropicArticle] = {}  # keyed by cleaned URL
        worked = []
        for source, fetch in (("feed", self._from_feeds), ("website", self._from_website)):
            try:
                found = fetch()
            except (httpx.HTTPError, ValueError) as exc:
                print(f"[anthropic] {source} failed: {exc}")
                continue
            worked.append(source)
            for article in found:
                if article.published_at < cutoff or not is_anthropic(article.url):
                    continue
                if article.url not in articles:
                    articles[article.url] = article
                elif source not in articles[article.url].found_by:
                    articles[article.url].found_by.append(source)

        if not worked:
            raise RuntimeError("Both the Anthropic feeds and anthropic.com failed")
        if worked == ["feed", "website"]:
            for article in articles.values():
                if article.found_by == ["website"]:
                    print(f"[anthropic] the feed is missing {article.url} (it may be behind)")
        return sorted(articles.values(), key=lambda a: a.published_at, reverse=True)

    def _from_feeds(self) -> list[AnthropicArticle]:
        articles = []
        for category, feed_url in FEEDS.items():
            for entry in feedparser.parse(self._get(feed_url)).entries:
                articles.append(
                    AnthropicArticle(
                        title=entry.title,
                        url=clean_url(entry.link),
                        description=entry.get("summary", ""),
                        published_at=datetime.fromtimestamp(
                            calendar.timegm(entry.published_parsed), tz=timezone.utc
                        ),
                        category=category,
                        found_by=["feed"],
                    )
                )
        return articles

    def _from_website(self) -> list[AnthropicArticle]:
        """Every post on the pages has a <time> date near a heading that links to it.
        The pages' CSS class names are machine-generated and change, so they aren't used."""
        articles = []
        for category, page_url in PAGES.items():
            page = BeautifulSoup(self._get(page_url), "html.parser")
            before = len(articles)
            for time in page.find_all("time"):
                box = time.parent  # climb to the smallest block holding both date and heading
                while box is not None and not box.find(["h2", "h3", "h4"]):
                    box = box.parent
                if box is None:
                    continue
                heading = box.find(["h2", "h3", "h4"])
                link = heading.find_parent("a") or heading.find("a")
                try:
                    published_at = datetime.strptime(time.get_text(strip=True), "%b %d, %Y")
                except ValueError:
                    continue  # not a date we recognise
                if link is None or not link.get("href"):
                    continue
                description = box.find("p")
                articles.append(
                    AnthropicArticle(
                        title=heading.get_text(strip=True),
                        url=clean_url(link["href"]),
                        description=description.get_text(strip=True) if description else "",
                        published_at=published_at.replace(tzinfo=timezone.utc),
                        category=category,
                        found_by=["website"],
                    )
                )
            if len(articles) == before:  # zero posts means the layout changed, not a quiet day
                raise ValueError(f"no posts found on {page_url}; the page layout may have changed")
        return articles

    @staticmethod
    def _get(url: str) -> bytes:
        response = httpx.get(url, headers=HEADERS, timeout=20, follow_redirects=True)
        response.raise_for_status()
        return response.content


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch recent posts from Anthropic")
    parser.add_argument("--hours", type=float, default=24, help="look-back window (default 24)")
    parser.add_argument("--url", help="print one article's content as Markdown and exit")
    args = parser.parse_args()

    scraper = AnthropicScraper()
    if args.url:
        print(scraper.get_article_markdown(args.url))
        return

    articles = scraper.get_articles(hours=args.hours)
    print(f"{len(articles)} article(s) in the last {args.hours:g} hours\n")
    for article in articles:
        sources = " + ".join(article.found_by)
        print(f"- {article.published_at:%Y-%m-%d} | {article.category} | {article.title}  [{sources}]")
        print(f"  {article.url}")


if __name__ == "__main__":
    scraper = AnthropicScraper()
    articles: list[AnthropicArticle] = scraper.get_articles(hours=100)
    for article in articles:
        print(article.published_at.date(), article.category, article.title)

    converter = DocumentConverter()
    result = converter.convert(articles[0].url)    # a real, current post
    print(result.document.export_to_markdown())
