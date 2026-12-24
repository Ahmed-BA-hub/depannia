"""What GET /health answers."""

from typing import Literal

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """Every part is really checked at each call; status "degraded" (HTTP 503) when one of them is down."""

    status: Literal["ok", "degraded"]
    postgresql: bool = Field(description="PostgreSQL answered SELECT 1")
    qdrant: bool = Field(description="Qdrant answered a count on the collection")
    reranker: bool = Field(description="The reranker server (TEI) is healthy")
    ollama: bool = Field(description="Ollama, which serves bge-m3 and Gemma, answered")
    engine: bool = Field(description="The RAG engine was loaded at startup, with its chunks")
    chunks: int = Field(ge=0, description="Chunks the engine loaded (792 for our 13 manuals)")
