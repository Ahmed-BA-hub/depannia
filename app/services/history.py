"""Saves in PostgreSQL each finished exchange (the conversation row the first time, then one message row) and the user's
opinion on an answer; reads back the last exchanges of a conversation."""

import logging
import uuid

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.chat import ChatFeedback, ChatMessage, ChatSession
from app.schemas.chat import CitationDTO

logger = logging.getLogger("uvicorn.error")


async def last_exchanges(db: AsyncSession, session_id: uuid.UUID) -> list[tuple[str, str]]:
    """The last 10 questions and answers of this conversation, oldest first. None if PostgreSQL is down: the new question is
    then answered alone."""
    try:
        query = select(ChatMessage.prompt, ChatMessage.answer).where(ChatMessage.session_id == session_id)
        rows = (await db.execute(query.order_by(ChatMessage.id.desc()).limit(10))).all()
        return [(prompt, answer) for prompt, answer in reversed(rows)]
    except Exception:
        logger.exception("The conversation could not be read in PostgreSQL")
        return []
    finally:
        await db.close()  # gives the connection back while Gemma writes; save_exchange will take one again


async def save_exchange(
    db: AsyncSession,
    session_id: uuid.UUID,
    prompt: str,
    answer: str,
    citations: list[CitationDTO],
    ttft_ms: int | None,
    latency_ms: int,
) -> int:
    # The conversation row first, since the message's foreign key points to it. ON CONFLICT DO NOTHING: if it already
    # exists (an earlier question, or two answers of a new conversation ending together), PostgreSQL keeps it as it is.
    await db.execute(insert(ChatSession).values(id=session_id).on_conflict_do_nothing())
    message = ChatMessage(
        session_id=session_id,
        prompt=prompt,
        answer=answer,
        chunk_ids=[c.chunk_id for c in citations],
        pages=[c.page for c in citations],
        ttft_ms=ttft_ms,
        latency_ms=latency_ms,
    )
    db.add(message)
    await db.commit()  # one transaction: both rows are saved, or neither
    return message.id


async def save_feedback(db: AsyncSession, message_id: int, helpful: bool) -> bool:
    """False if no answer has this id. merge: a second click replaces the first opinion."""
    if await db.get(ChatMessage, message_id) is None:
        return False
    await db.merge(ChatFeedback(message_id=message_id, helpful=helpful))
    await db.commit()
    return True
