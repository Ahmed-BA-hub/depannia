"""Settings, read from environment variables. The real values live in .env (git-ignored); .env.example lists them.

The services read their own four: QDRANT_URL, QDRANT_COLLECTION and RERANKER_URL (rag_engine.py), LLM_MODEL
(conversation.py).
"""

import os

from dotenv import load_dotenv
from sqlalchemy import URL

load_dotenv()  # copies .env into the environment (a variable already set wins), before anything reads it


def database_url() -> URL:
    """PostgreSQL address for SQLAlchemy, with asyncpg (the async driver), built from the POSTGRES_* values docker
    compose also uses: the password is written only once, in .env."""
    return URL.create(
        "postgresql+asyncpg",
        username=os.getenv("POSTGRES_USER"),
        password=os.getenv("POSTGRES_PASSWORD"),
        host=os.getenv("POSTGRES_HOST", "127.0.0.1"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        database=os.getenv("POSTGRES_DB"),
    )
