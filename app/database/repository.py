"""Repository: the one place that reads and writes the database.

    from app.database.connection import SessionLocal
    from app.database.repository import Repository

    with SessionLocal() as session:
        repo = Repository(session)
        new = repo.save_openai_articles(articles)          # create (skips ones already stored)
        recent = repo.list_recent(OpenAIArticleRecord)      # read
        repo.set_content(recent[0], "# Markdown ...")       # update
        repo.delete(recent[0])                              # delete
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import TypeVar

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.database.models import AnthropicArticleRecord, OpenAIArticleRecord, YouTubeVideoRecord
from app.scrapers.anthropic import AnthropicArticle
from app.scrapers.openai import OpenAIArticle
from app.scrapers.youtube import ChannelVideo

Record = TypeVar("Record", YouTubeVideoRecord, OpenAIArticleRecord, AnthropicArticleRecord)


class Repository:
    def __init__(self, session: Session) -> None:
        self.session = session

    # ---- Create: each returns how many items were new (already-stored ones are skipped) ----

    def save_youtube_videos(self, videos: list[ChannelVideo]) -> int:
        rows = [
            {**v.model_dump(exclude={"transcript"}), "content": v.transcript.text if v.transcript else None}
            for v in videos
        ]
        return self._insert_new(YouTubeVideoRecord, rows, unique_column="video_id")

    def save_openai_articles(self, articles: list[OpenAIArticle]) -> int:
        return self._insert_new(OpenAIArticleRecord, [a.model_dump() for a in articles], "url")

    def save_anthropic_articles(self, articles: list[AnthropicArticle]) -> int:
        return self._insert_new(AnthropicArticleRecord, [a.model_dump() for a in articles], "url")

    # ---- Read ----

    def get(self, table: type[Record], record_id: int) -> Record | None:
        return self.session.get(table, record_id)

    def list_recent(self, table: type[Record], hours: float = 24) -> list[Record]:
        """Items published within the last ``hours``, newest first."""
        cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
        query = select(table).where(table.published_at >= cutoff).order_by(table.published_at.desc())
        return list(self.session.scalars(query))

    def list_without_content(
        self, table: type[Record], max_attempts: int = 3, limit: int = 20
    ) -> list[Record]:
        """Items still waiting for their content, newest first, skipping ones that failed too often."""
        query = (
            select(table)
            .where(table.content.is_(None), table.content_attempts < max_attempts)
            .order_by(table.published_at.desc())
            .limit(limit)
        )
        return list(self.session.scalars(query))

    # ---- Update ----

    def set_content(self, record: Record, content: str | None) -> None:
        """Records one attempt at fetching the content; pass None if the attempt failed."""
        record.content_attempts += 1
        if content is not None:
            record.content = content
        self.session.commit()

    # ---- Delete ----

    def delete(self, record: Record) -> None:
        self.session.delete(record)
        self.session.commit()

    # ---- Helpers ----

    def _insert_new(self, table: type[Record], rows: list[dict], unique_column: str) -> int:
        """Inserts the rows; a row whose ``unique_column`` value is already stored is skipped."""
        if not rows:
            return 0
        statement = (
            insert(table)
            .values(rows)
            .on_conflict_do_nothing(index_elements=[unique_column])
            .returning(table.id)
        )
        inserted = self.session.execute(statement).all()
        self.session.commit()
        return len(inserted)
