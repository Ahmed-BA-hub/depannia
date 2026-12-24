"""Saves each finished exchange in PostgreSQL: the conversation row the first time, then one message row."""

import uuid

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.chat import ChatMessage, ChatSession
from app.schemas.chat import CitationDTO


async def save_exchange(
    db: AsyncSession,
    session_id: uuid.UUID,
    prompt: str,
    answer: str,
    citations: list[CitationDTO],
    ttft_ms: int | None,
    latency_ms: int,
) -> None:
    # The conversation row first, since the message's foreign key points to it. ON CONFLICT DO NOTHING: if it already
    # exists (an earlier question, or two answers of a new conversation ending together), PostgreSQL keeps it as it is.
    await db.execute(insert(ChatSession).values(id=session_id).on_conflict_do_nothing())
    db.add(
        ChatMessage(
            session_id=session_id,
            prompt=prompt,
            answer=answer,
            chunk_ids=[c.chunk_id for c in citations],
            pages=[c.page for c in citations],
            ttft_ms=ttft_ms,
            latency_ms=latency_ms,
        )
    )
    await db.commit()  # one transaction: both rows are saved, or neither
