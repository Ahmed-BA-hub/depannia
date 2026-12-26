"""The chat contracts (DTOs), checked by Pydantic v2: a bad request gets a 422 before our code runs, and Swagger
(/docs) shows every field with its limits."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

EXAMPLE = "My Beko DFN28R22B dishwasher shows E:02 and stops washing. What is happening?"
STREAM_EXAMPLE = (  # what curl -N printed for EXAMPLE, shortened: one StreamChunkDTO per "data:" line
    'data: {"type":"status","message":"Searching the manuals: hybrid search, then reranking...",'
    '"session_id":"50cf0a9d-64a6-471f-a9e3-3a20797c39c9"}\n\n'
    'data: {"type":"sources","citations":[{"chunk_id":"beko_dfn28r22b_39","document_id":"beko_dfn28r22b.pdf",'
    '"appliance":"Beko DFN28R22B","page":34,"section":"End of programme","score":0.992,"content":"## End of programme ..."}]}\n\n'
    'data: {"type":"status","message":"Search finished, writing the answer..."}\n\n'
    'data: {"type":"token","content":"If"}\n\n'
    'data: {"type":"token","content":" the"}\n\n'
    'data: {"type":"done","session_id":"50cf0a9d-64a6-471f-a9e3-3a20797c39c9","message_id":72,"ttft_ms":455,"total_latency_ms":1825}\n\n'
)


class QueryRequest(BaseModel):
    """What the client sends to POST /api/v1/chat/stream. No filter field: the model is read in the prompt (spot_filter),
    and both searches are then limited to its manual."""

    model_config = ConfigDict(
        extra="forbid",  # unknown fields are refused
        str_strip_whitespace=True,  # "   " counts as empty
        json_schema_extra={"examples": [{"prompt": EXAMPLE}]},
    )

    prompt: str = Field(min_length=3, max_length=1000, description="The question, about one of our 13 appliances")
    session_id: UUID | None = Field(
        default=None,
        description="Groups this exchange with the earlier ones of the same conversation in PostgreSQL, so a question can refer "
        "to the earlier ones (send back the session_id of the first status event or of done); leave it out to start a new conversation",
    )


class CitationDTO(BaseModel):
    """One of the reranker's best 3 excerpts, numbered [1], [2] or [3] in Gemma's answer."""

    chunk_id: str = Field(
        min_length=1, description="The chunk's readable id: its manual and its number in it, e.g. beko_dfn28r22b_39"
    )
    document_id: str = Field(min_length=1, description="The manual's file, e.g. beko_dfn28r22b.pdf")
    appliance: str = Field(description="Brand and model, e.g. Beko DFN28R22B")
    page: int = Field(ge=1, description="Page in the manual")
    section: str = Field(description="Section title in the manual")
    score: float = Field(ge=0, le=1, description="Cross-encoder relevance, from 0 to 1")
    content: str = Field(min_length=1, description="The whole chunk text, with no length cap, for the Source Drawer")


class StreamChunkDTO(BaseModel):
    """One Server-Sent Event: its "data:" line is this object in JSON, with only the fields of its type.
    Order: status, sources, status, token (one per piece of the answer), done; or error if the answer fails midway."""

    type: Literal["status", "sources", "token", "done", "error"]
    message: str | None = Field(default=None, description="status, error: a sentence for the user")
    citations: list[CitationDTO] | None = Field(
        default=None, description="sources: the reranker's best 3 excerpts, [1] first (Gemma reads them when it answers)"
    )
    content: str | None = Field(default=None, description="token: the next piece of the answer")
    session_id: UUID | None = Field(default=None, description="first status, done: send it back to continue the conversation")
    message_id: int | None = Field(
        default=None, description="done: the saved answer, to send with a feedback; absent if not saved"
    )
    ttft_ms: int | None = Field(default=None, ge=0, description="done: question -> first token, in ms")
    total_latency_ms: int | None = Field(default=None, ge=0, description="done: question -> last token, in ms")


class FeedbackRequest(BaseModel):
    """What the client sends to POST /api/v1/feedback: the user's opinion on one answer."""

    model_config = ConfigDict(extra="forbid")

    # At most PostgreSQL's largest integer: beyond it, the search for the answer would fail (500)
    message_id: int = Field(ge=1, le=2**31 - 1, description="The message_id of the answer's done event")
    helpful: bool = Field(description="true: thumb up, false: thumb down")
