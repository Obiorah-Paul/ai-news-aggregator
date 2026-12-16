"""Creates all tables in the database. Safe to run again: existing tables are left alone.

From the repo root (with the database running):
    uv run python -m app.database.create_tables
"""

from app.database.connection import engine, settings
from app.database.models import Base


def create_tables() -> None:
    Base.metadata.create_all(engine)


if __name__ == "__main__":
    create_tables()
    tables = ", ".join(Base.metadata.tables)
    print(f"Tables ready in '{settings.postgres_db}' on {settings.postgres_host}:{settings.postgres_port}: {tables}")
