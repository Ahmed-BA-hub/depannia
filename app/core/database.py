"""PostgreSQL through SQLAlchemy 2.0 async and the asyncpg driver: one pool of connections for the whole app,
one session per request (FastAPI Depends), and no call that blocks the event loop."""

from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.core.config import database_url

db_engine = create_async_engine(database_url())  # the pool: it opens its first connection at the first query
SessionLocal = async_sessionmaker(db_engine, expire_on_commit=False)  # objects stay readable after a commit


class Base(DeclarativeBase):
    """Parent of our tables (app/models): it gathers them for create_all."""


async def get_db() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency: a session for this request, closed (its connection back in the pool) when the request ends."""
    async with SessionLocal() as session:
        yield session
