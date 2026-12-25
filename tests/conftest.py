"""Shared fixtures (session 6). The API and the RAG engine are the real ones; only the servers they call are mocked: Qdrant, the
reranker (TEI), Ollama and PostgreSQL. So the tests need no network, no GPU and no model."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import httpx
import ollama
import pytest

from app.core.database import get_db
from app.main import app
from app.services import rag_engine

BEKO = {"source": "beko_bdis35030.pdf", "brand": "Beko", "model": "BDIS35030", "category": "dishwasher"}
BOSCH = {"source": "bosch_wau28460my.pdf", "brand": "Bosch", "model": "WAU28460MY", "category": "washing machine"}
CHUNKS = [
    {**BEKO, "chunk_id": "beko_1", "page": 43, "section": "Error codes", "content": "E06: the temperature sensor is faulty."},
    {**BEKO, "chunk_id": "beko_2", "page": 44, "section": "Error codes", "content": "E02: water outage. Check the water supply."},
    {**BEKO, "chunk_id": "beko_3", "page": 19, "section": "Salt", "content": "Fill the salt compartment with softening salt."},
    {**BOSCH, "chunk_id": "bosch_1", "page": 43, "section": "Faults", "content": "Leaking from the door: clean the rubber seal."},
]
ANSWER = ["The temperature ", "sensor is faulty ", "[1]."]  # what Gemma "writes", piece by piece


@pytest.fixture
def mock_qdrant_client(monkeypatch):
    """Qdrant: the 4 chunks when the engine starts, then always the 3 Beko ones, as its filter on the model would do."""
    points = [SimpleNamespace(id=chunk["chunk_id"], score=0.6, payload=chunk) for chunk in CHUNKS]
    client = MagicMock()
    client.scroll.return_value = (points, None)
    client.query_points.return_value.points = points[:3]
    monkeypatch.setattr(rag_engine, "QdrantClient", lambda **settings: client)
    return client


@pytest.fixture
def mock_cross_encoder(monkeypatch):
    """The reranker: gives the candidates these three scores, in order. A test can change them."""
    client = MagicMock(scores=[0.9, 0.5, 0.1])
    client.post.return_value.json = lambda: [{"index": i, "score": score} for i, score in enumerate(client.scores)]
    monkeypatch.setattr(httpx, "Client", lambda **settings: client)
    return client


@pytest.fixture
def mock_ollama(monkeypatch):
    """Ollama: a fixed vector for bge-m3, and Gemma's answer as a stream (a generator, like the real one). A test can change it."""
    mock = MagicMock(answer=ANSWER)
    mock.embed.return_value.embeddings = [[0.1] * 1024]
    mock.chat.side_effect = lambda **settings: (SimpleNamespace(message=SimpleNamespace(content=piece)) for piece in mock.answer)
    for name in ("embed", "chat", "ps"):
        monkeypatch.setattr(ollama, name, getattr(mock, name))
    return mock


@pytest.fixture
def engine(mock_qdrant_client, mock_cross_encoder, mock_ollama):
    """The real RAG engine, on the mocked servers."""
    return rag_engine.RagEngine()


@pytest.fixture
def db():
    """A database session that records what the API executes, adds, merges and commits. A saved answer gets the id 7."""
    session = MagicMock(execute=AsyncMock(), commit=AsyncMock(), get=AsyncMock(), merge=AsyncMock())
    session.add.side_effect = lambda row: setattr(row, "id", 7)
    return session


@pytest.fixture
async def async_client(engine, db):
    """Calls the API in memory, without a server. ASGITransport does not run the lifespan (real models, real tables), so the
    engine is set here."""
    app.state.engine = engine
    app.dependency_overrides[get_db] = lambda: db
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)  # an unexpected error gives a 500, as in production
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
    app.dependency_overrides.clear()
