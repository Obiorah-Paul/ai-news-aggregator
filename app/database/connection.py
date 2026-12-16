"""Database connection: reads the settings from docker/.env and creates the SQLAlchemy engine."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# The same .env that docker compose uses, so the app and the container always agree.
ENV_FILE = Path(__file__).resolve().parents[2] / "docker" / ".env"


class DatabaseSettings(BaseSettings):
    """Values come from docker/.env (or environment variables); the defaults match .env.example."""

    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

    postgres_user: str = "ai_news"
    postgres_password: str = "ai_news_password"
    postgres_db: str = "ai_news"
    postgres_host: str = "localhost"
    postgres_port: int = 5432

    @property
    def url(self) -> str:
        return (
            f"postgresql+psycopg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


settings = DatabaseSettings()
engine = create_engine(settings.url)
SessionLocal = sessionmaker(engine)  # SessionLocal() opens a new session (a conversation with the database)
