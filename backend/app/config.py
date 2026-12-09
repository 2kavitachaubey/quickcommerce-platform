"""Application settings, loaded from environment variables (.env in development).

Secrets never live in code: copy .env.example to .env and fill in real values.
"""
import os

from dotenv import load_dotenv

load_dotenv()


class Settings:
    # SQLite works out of the box for local dev; use PostgreSQL in docker/production, e.g.
    # postgresql+psycopg2://postgres:postgres@localhost:5432/quickcommerce
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./dev.db")
    # Render/Heroku/Neon hand out "postgres://..." which SQLAlchemy 2.0 rejects.
    if DATABASE_URL.startswith("postgres://"):
        DATABASE_URL = "postgresql+psycopg2://" + DATABASE_URL[len("postgres://"):]

    JWT_SECRET: str = os.getenv("JWT_SECRET", "dev-only-insecure-secret-change-me-in-env-file")
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "60"))

    CORS_ORIGINS: list[str] = [
        o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",") if o.strip()
    ]


settings = Settings()
