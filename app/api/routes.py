"""The endpoints: GET /health, POST /api/v1/chat/stream (Server-Sent Events) and POST /api/v1/feedback."""

import asyncio
import logging
import uuid
from collections.abc import Awaitable
from typing import Annotated

import ollama
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette.sse import EventSourceResponse

from app.core.database import get_db
from app.schemas.chat import STREAM_EXAMPLE, CitationDTO, FeedbackRequest, QueryRequest, StreamChunkDTO
from app.schemas.health import HealthResponse
from app.services.history import last_exchanges, save_exchange, save_feedback

router = APIRouter()
logger = logging.getLogger("uvicorn.error")  # uvicorn's own logger: our lines appear in its console
Db = Annotated[AsyncSession, Depends(get_db)]  # a parameter typed Db receives this request's database session


async def is_up(check: Awaitable) -> bool:
    """True if the check answers within 3 s; False if it fails or hangs."""
    try:
        await asyncio.wait_for(check, timeout=3)
        return True
    except Exception:  # noqa: BLE001 -- any failure (refused, timeout, error) simply means "down"
        return False


@router.get(
    "/health",
    response_model=HealthResponse,
    tags=["health"],
    responses={503: {"model": HealthResponse, "description": "At least one part is down (status degraded)"}},
)
async def health(request: Request, response: Response, db: Db) -> HealthResponse:
    """Checks each part for real at every call: SELECT 1 on PostgreSQL, a count on the Qdrant collection, the reranker's
    own health check, Ollama (which serves bge-m3 and Gemma) answering, and the engine loaded at startup.
    503 when one is down, so a Docker healthcheck sees it."""
    rag = request.app.state.engine
    checks = {
        "postgresql": await is_up(db.execute(text("SELECT 1"))),
        "qdrant": await is_up(asyncio.to_thread(rag.qdrant.count, rag.collection)),  # sync clients: in a thread
        "reranker": await is_up(asyncio.to_thread(lambda: rag.reranker.get("/health").raise_for_status())),
        "ollama": await is_up(asyncio.to_thread(ollama.ps)),
        "engine": len(rag.chunks) > 0,
    }
    response.status_code = 200 if all(checks.values()) else 503
    return HealthResponse(status="ok" if all(checks.values()) else "degraded", chunks=len(rag.chunks), **checks)


def event(**fields) -> str:
    """One SSE event: the StreamChunkDTO in JSON, without its empty fields (sse-starlette adds the "data: ")."""
    return StreamChunkDTO(**fields).model_dump_json(exclude_none=True)


class SSEResponse(EventSourceResponse):
    """sse-starlette's response with its media type on the class, where FastAPI reads it for Swagger."""

    media_type = "text/event-stream"


@router.post(
    "/api/v1/chat/stream",
    response_class=SSEResponse,
    tags=["chat"],
    responses={
        200: {
            "model": StreamChunkDTO,
            "description": "Server-Sent Events: each data line is one "
            "StreamChunkDTO in JSON. Order: status, sources, status, token (many), done; or error.",
            "content": {"text/event-stream": {"schema": {"type": "object"}, "example": STREAM_EXAMPLE}},
        }
    },
)
async def chat_stream(body: QueryRequest, request: Request, db: Db) -> SSEResponse:
    """Streams the answer token by token. All the slow work runs in the engine's worker threads (query_rag), so the
    event loop keeps serving other requests; if the client leaves, the engine is closed and Gemma stops writing."""
    rag, session_id = request.app.state.engine, body.session_id or uuid.uuid4()
    history = await last_exchanges(db, session_id)  # so that "how often should I do that?" can be understood

    async def events():
        citations = []
        yield event(type="status", message="Searching the manuals: hybrid search, then reranking...", session_id=session_id)
        pieces = rag.query_rag(body.prompt, history)
        try:
            async for kind, value in pieces:  # also a "retrieval" piece (the rankings, for the scripts): ignored here
                if kind == "sources":
                    citations = [CitationDTO(**source) for source in value]  # n and category, not in CitationDTO, are ignored
                    yield event(type="sources", citations=citations)
                    yield event(type="status", message="Search finished, writing the answer...")
                elif kind == "token":
                    yield event(type="token", content=value)
                elif kind == "done":  # the engine's timings, in ms: ttft = question -> first token, total = -> last token
                    timings, message_id = value["timings"], None
                    logger.info("Answered, engine timings in ms: %s", timings)
                    try:  # the answer is complete: a failed save is logged, and the client still gets done
                        message_id = await save_exchange(
                            db, session_id, body.prompt, value["answer"], citations, timings["ttft"], timings["total"]
                        )
                    except Exception:
                        logger.exception("The exchange could not be saved in PostgreSQL")
                    yield event(
                        type="done",
                        session_id=session_id,
                        message_id=message_id,
                        ttft_ms=timings["ttft"],
                        total_latency_ms=timings["total"],
                    )
        except asyncio.CancelledError:  # the client closed the connection (Stop button, Ctrl+C in curl)
            logger.info("Client left: closing the engine, Gemma stops writing")
            raise
        except Exception:  # the HTTP status (200) is already sent: report the failure as a last event
            logger.exception("The answer failed midway")
            yield event(type="error", message="The answer could not be completed. Please try again.")
        finally:
            await pieces.aclose()  # runs query_rag's finally, which closes stream() and so Ollama's stream

    return SSEResponse(events())


@router.post("/api/v1/feedback", status_code=204, tags=["chat"], responses={404: {"description": "No answer has this id"}})
async def feedback(body: FeedbackRequest, db: Db) -> None:
    """Saves the user's opinion on an answer (thumb up or down)."""
    if not await save_feedback(db, body.message_id, body.helpful):
        raise HTTPException(404, "No answer has this id")
