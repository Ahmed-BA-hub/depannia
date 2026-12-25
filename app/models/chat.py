"""The three tables: a conversation (chat_sessions), its exchanges, one question and its answer (chat_messages), and what the
user thought of an answer (chat_feedback)."""

import uuid
from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class ChatSession(Base):
    __tablename__ = "chat_sessions"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)  # the session_id the client sends back to continue
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ChatMessage(Base):
    __tablename__ = "chat_messages"
    id: Mapped[int] = mapped_column(primary_key=True)  # 1, 2, 3... numbered by PostgreSQL
    session_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("chat_sessions.id"), index=True)
    prompt: Mapped[str] = mapped_column(Text)
    answer: Mapped[str] = mapped_column(Text)
    chunk_ids: Mapped[list[str]] = mapped_column(JSON)  # the excerpts cited [1], [2], [3], in that order
    pages: Mapped[list[int]] = mapped_column(JSON)  # their pages in the manual, same order
    ttft_ms: Mapped[int | None]  # question -> first token (None if no token came)
    latency_ms: Mapped[int]  # question -> last token
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ChatFeedback(Base):
    __tablename__ = "chat_feedback"
    message_id: Mapped[int] = mapped_column(ForeignKey("chat_messages.id"), primary_key=True)  # one opinion per answer
    helpful: Mapped[bool]  # thumb up or thumb down
