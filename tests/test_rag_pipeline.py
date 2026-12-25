"""Unit tests: the request's validation, the RRF formula, and the paths of the RAG engine."""

import pytest
from pydantic import ValidationError

from app.schemas.chat import QueryRequest
from app.services.rag_engine import REFUSAL

URL = "/api/v1/chat/stream"
QUESTION = "What does E06 mean on my Beko BDIS35030?"


# ── The request (Pydantic) ──


@pytest.mark.parametrize("prompt", ["", "   ", "ab", "x" * 1001], ids=["empty", "spaces", "too short", "too long"])
async def test_bad_prompt_gives_422(async_client, prompt):
    response = await async_client.post(URL, json={"prompt": prompt})
    assert response.status_code == 422
    assert set(response.json()["detail"][0]) == {"loc", "msg", "type"}  # what was typed is not sent back


@pytest.mark.parametrize("field", [{"top_k": 5}, {"session_id": "default-session"}], ids=["top_k", "session_id not a UUID"])
async def test_refused_field_gives_422(async_client, field):
    """The template's fields: our API has no top_k, and its session_id is a UUID."""
    response = await async_client.post(URL, json={"prompt": QUESTION, **field})
    assert response.status_code == 422


def test_prompt_length_limits():
    assert QueryRequest(prompt="  abc  ").prompt == "abc"  # 3 characters, spaces around removed
    assert len(QueryRequest(prompt="x" * 1000).prompt) == 1000
    with pytest.raises(ValidationError):
        QueryRequest(prompt="x" * 1001)


# ── The search ──


def test_rrf_formula(engine):
    """b is in both lists: 1/(60+2) + 1/(60+1). The scores 0.9, 0.8, 12 and 7 don't count, only the ranks."""
    fused = engine.reciprocal_rank_fusion(dense=[("a", 0.9), ("b", 0.8)], sparse=[("b", 12.0), ("c", 7.0)])
    assert [chunk_id for chunk_id, _ in fused] == ["b", "a", "c"]
    assert [score for _, score in fused] == pytest.approx([1 / 62 + 1 / 61, 1 / 61, 1 / 62])


def test_search_is_limited_to_the_model_named(engine, mock_qdrant_client):
    found = engine.retrieve("Where do I find the salt and the rubber seal of my Beko BDIS35030?")
    query_filter = mock_qdrant_client.query_points.call_args.kwargs["query_filter"]
    assert query_filter.must[0].match.any == ["BDIS35030"]  # the dense search
    assert [chunk_id for chunk_id, _ in found["bm25"]] == ["beko_3"]  # the word search: "rubber seal" is in the Bosch manual


def test_reranker_changes_the_order(engine, mock_cross_encoder):
    mock_cross_encoder.scores = [0.1, 0.5, 0.9]
    found = engine.retrieve(QUESTION)
    assert [chunk_id for chunk_id, _ in found["fused"]] == ["beko_1", "beko_2", "beko_3"]
    assert [chunk_id for chunk_id, _ in found["final"]] == ["beko_3", "beko_2", "beko_1"]


# ── The answer ──


def test_normal_answer(engine, mock_ollama):
    result = engine.answer(QUESTION)
    assert result["answer"] == "The temperature sensor is faulty [1]."
    assert result["refused"] is False
    assert [(source["n"], source["page"], source["score"]) for source in result["sources"]] == [
        (1, 43, 0.9),
        (2, 44, 0.5),
        (3, 19, 0.1),
    ]
    prompt = mock_ollama.chat.call_args.kwargs["messages"][1]["content"]
    assert "[1] Notice Beko BDIS35030 (dishwasher), page 43" in prompt and prompt.endswith(f"Question: {QUESTION}")


def test_only_the_excerpts_numbers_are_cited(engine, mock_ollama):
    """Gemma read 3 excerpts: any other number disappears, even when the stream cuts the citation in two."""
    mock_ollama.answer = ["Tap O [4].", " Select the freezer [2,", " 4]. It", " shows “[ ]” [14.", "1] for 3 s", " [1, 3]."]
    events = list(engine.stream(QUESTION))
    sent = [value for kind, value in events if kind == "token"]
    assert sent == ["Tap O.", " Select the freezer", " [2]. It", " shows “[ ]”", " for 3 s", " [1, 3]."]
    assert events[-1][1]["answer"] == "".join(sent)  # what is saved is what was shown


@pytest.mark.parametrize(
    ("question", "reply"),
    [
        ("My dishwasher shows E06", "Which brand and model is your appliance?"),
        ("My Bosch washing machine won't drain", "Which model is your Bosch washing machine?"),
        ("My Samsung oven won't heat", "DépannIA has no Samsung oven manual."),
    ],
    ids=["no brand", "brand only", "no such manual"],
)
def test_no_model_named_asks_for_it(engine, mock_ollama, question, reply):
    result = engine.answer(question)
    assert reply in result["answer"] and result["sources"] == []
    mock_ollama.chat.assert_not_called()  # Gemma is not needed


def test_topic_missing_from_the_manual_asks_back(engine, mock_ollama):
    """Coverage check: "leaking" and "door" are only in the Bosch manual."""
    result = engine.answer("My Beko BDIS35030 is leaking from the door")
    assert result["answer"].startswith(REFUSAL) and result["answer"].endswith("Is it one of these?")
    mock_ollama.chat.assert_not_called()


def test_unknown_error_code_lists_the_known_ones(engine, mock_ollama):
    """E99 is not in the manual, although "water" and "supply" are."""
    result = engine.answer("My Beko BDIS35030 shows E99. Is it the water supply?")
    assert "the codes E02, E06" in result["answer"]
    mock_ollama.chat.assert_not_called()


def test_low_reranker_score_refuses(engine, mock_cross_encoder, mock_ollama):
    mock_cross_encoder.scores = [0.01, 0.01, 0.01]  # under MIN_SCORE (0.03)
    result = engine.answer("How much is the salt for my Beko BDIS35030?")
    assert result["answer"] == REFUSAL and result["refused"] is True
    mock_ollama.chat.assert_not_called()


def test_known_error_code_is_answered_despite_a_low_score(engine, mock_cross_encoder):
    """The reranker scores French badly, so a code that the manual lists always goes to Gemma."""
    mock_cross_encoder.scores = [0.01, 0.01, 0.01]
    assert engine.answer(QUESTION)["refused"] is False


async def test_leaving_early_stops_gemma(engine, mock_ollama):
    """The Stop button: closing query_rag closes Ollama's stream."""
    stream = mock_ollama.chat()
    mock_ollama.chat.side_effect = lambda **settings: stream
    pieces = engine.query_rag(QUESTION)
    async for kind, _ in pieces:
        if kind == "token":  # the first word, of three
            break
    await pieces.aclose()
    assert list(stream) == []  # closed: the last two pieces were never read
