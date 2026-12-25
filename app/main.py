"""DépannIA API (session 4): FastAPI, Pydantic v2 DTOs, Server-Sent Events and PostgreSQL (SQLAlchemy 2.0 async).
Run from the repo root:  uvicorn app.main:app --port 8000     Swagger: http://127.0.0.1:8000/docs
"""

import asyncio
import logging
from contextlib import asynccontextmanager

import ollama
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api.routes import router
from app.core.database import Base, db_engine
from app.models import chat  # noqa: F401 -- explicit: create_all must see our tables (routes.py also imports them)
from app.services.rag_engine import LLM_MODEL, OPTIONS, RagEngine

logger = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: create the tables if missing, load Gemma, then the RAG engine once (chunks, BM25, clients, bge-m3).
    Shutdown: close the PostgreSQL connection pool."""
    async with db_engine.begin() as connection:  # first, so a stopped PostgreSQL stops startup before the models load
        # One backend at a time (Kubernetes starts two together): the second waits here, then finds the tables already made
        await connection.execute(text("SELECT pg_advisory_xact_lock(1)"))
        await connection.run_sync(Base.metadata.create_all)
    # A one-token reply loads Gemma into the GPU now, with the engine's options so Ollama never reloads it: the first
    # question does not wait for it. Gemma goes before bge-m3: loaded after it, Gemma would push it out of the GPU.
    await asyncio.to_thread(
        ollama.chat,
        model=LLM_MODEL,
        messages=[{"role": "user", "content": "Hi"}],
        options={**OPTIONS, "num_predict": 1},
        keep_alive="1h",
    )
    app.state.engine = await asyncio.to_thread(RagEngine)  # in a thread, like every slow call: the event loop stays free
    logger.info("DépannIA ready: %d chunks, engine loaded in %s s", len(app.state.engine.chunks), app.state.engine.load_s)
    yield
    await db_engine.dispose()


app = FastAPI(
    title="DépannIA API",
    version="1.0.0",
    lifespan=lifespan,
    description="Questions about 13 household-appliance manuals, answered with cited pages and streamed (SSE).",
)
app.include_router(router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],  # only the session 5 site may call us, never "*"
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, exc: RequestValidationError) -> JSONResponse:
    """422 in FastAPI's documented shape (loc, msg, type), without echoing the request's content back."""
    return JSONResponse(
        status_code=422, content={"detail": [{"loc": e["loc"], "msg": e["msg"], "type": e["type"]} for e in exc.errors()]}
    )


@app.exception_handler(Exception)
async def server_error(request: Request, exc: Exception) -> JSONResponse:
    """500: one clean JSON message; the traceback stays in the server log and is never sent to the client."""
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})
