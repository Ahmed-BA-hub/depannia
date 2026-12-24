"""First API tests (session 4). A fake engine and a fake database replace the real ones, so the tests need no GPU,
Qdrant, PostgreSQL or Ollama, and run in about 2 seconds.  Run:  pytest -v"""
import json
from unittest.mock import AsyncMock, MagicMock

import ollama
import pytest
from fastapi.testclient import TestClient

from app.core.database import get_db
from app.main import app

CITATION = {"chunk_id": "beko_dfn28r22b_39", "document_id": "beko_dfn28r22b.pdf", "appliance": "Beko DFN28R22B",
            "page": 31, "section": "Error codes", "score": 0.93, "content": "E:02 The filter is blocked."}


class FakeEngine:
    """Answers like RagEngine.query_rag, from fixed pieces."""
    collection, chunks = "depannia", [{}] * 792
    qdrant, reranker = MagicMock(), MagicMock()  # qdrant.count() and the reranker's /health simply answer

    async def query_rag(self, query):
        yield "retrieval", {}  # the rankings, for the scripts: the API ignores them
        yield "sources", [{"n": 1, "category": "dishwasher", **CITATION}]  # what source() gives: CitationDTO's fields + 2
        for piece in ["The filter ", "is blocked ", "[1]."]:
            yield "token", piece
        yield "done", {"answer": "The filter is blocked [1].", "refused": False, "timings": {"ttft": 400, "total": 900}}


@pytest.fixture
def db():
    """A fake database session: it records what the API executes, adds and commits."""
    return MagicMock(execute=AsyncMock(), commit=AsyncMock())


@pytest.fixture
def client(db, monkeypatch):
    app.state.engine = FakeEngine()
    app.dependency_overrides[get_db] = lambda: db
    monkeypatch.setattr(ollama, "ps", lambda: None)  # Ollama "answers" without running
    yield TestClient(app)  # no "with": the lifespan (real models, real tables) does not run
    app.dependency_overrides.clear()


def test_empty_prompt_gives_422(client):
    response = client.post("/api/v1/chat/stream", json={"prompt": ""})
    assert response.status_code == 422
    error = response.json()["detail"][0]
    assert error["loc"] == ["body", "prompt"]
    assert set(error) == {"loc", "msg", "type"}  # our handler's clean shape: the user's input is not echoed back


def test_health_answers(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "postgresql": True, "qdrant": True, "reranker": True, "ollama": True,
                               "engine": True, "chunks": 792}


def test_health_degraded_when_postgresql_down(client, db):
    db.execute.side_effect = ConnectionRefusedError  # the fake database now fails, like a stopped PostgreSQL
    response = client.get("/health")
    assert response.status_code == 503
    assert response.json() == {"status": "degraded", "postgresql": False, "qdrant": True, "reranker": True, "ollama": True,
                               "engine": True, "chunks": 792}


def test_stream_sends_status_sources_tokens_done(client, db):
    with client.stream("POST", "/api/v1/chat/stream", json={"prompt": "My Beko DFN28R22B shows E:02"}) as response:
        events = [json.loads(line[5:]) for line in response.iter_lines() if line.startswith("data:")]
    assert [e["type"] for e in events] == ["status", "sources", "status", "token", "token", "token", "done"]
    assert events[1]["citations"] == [CITATION]  # n and category are left out: CitationDTO has no such fields
    assert "".join(e["content"] for e in events if e["type"] == "token") == "The filter is blocked [1]."
    assert (events[-1]["ttft_ms"], events[-1]["total_latency_ms"]) == (400, 900)  # the engine's timings, passed on
    assert events[-1]["session_id"] == events[0]["session_id"]
    saved = db.add.call_args_list[-1].args[0]  # the message row, saved when the stream ended
    assert (saved.chunk_ids, saved.pages, saved.answer, saved.latency_ms) == (["beko_dfn28r22b_39"], [31],
                                                                              "The filter is blocked [1].", 900)
    db.commit.assert_awaited_once()
