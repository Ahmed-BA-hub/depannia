"""Unit tests: the request's validation, the RRF formula, and the paths of the RAG engine."""

import pytest
from pydantic import ValidationError

from app.core.appliances import complete
from app.schemas.chat import QueryRequest
from app.services.conversation import CHAT, IN_A_MANUAL, REWRITE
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
        ("What does E06 mean?", "That depends on the model."),
        ("Which washing machines do you have?", "LG F4V309WNW"),
        ("Beko BDIS35030", "What is the problem with your Beko BDIS35030?"),
    ],
    ids=["no brand", "brand only", "no such manual", "code only", "what it covers", "model only"],
)
def test_a_missing_piece_is_asked_for(engine, mock_ollama, question, reply):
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
    stream = mock_ollama.chat(stream=True)
    mock_ollama.chat.side_effect = lambda **settings: stream
    pieces = engine.query_rag(QUESTION)
    async for kind, _ in pieces:
        if kind == "token":  # the first word, of three
            break
    await pieces.aclose()
    assert list(stream) == []  # closed: the last two pieces were never read


# ── The conversation and the general questions ──

OE = "What does OE mean on my LG F4V309WNW?"
E06 = ("What does E06 mean on my Beko BDIS35030?", "The temperature sensor is faulty [1].")


def last_call(mock_ollama):
    """What Gemma was asked last: the rules (system) and the message."""
    return [message["content"] for message in mock_ollama.chat.call_args.kwargs["messages"]]


@pytest.mark.parametrize(
    ("earlier", "question", "expected"),
    [
        (["And on my LG, how do I stop the beeps?", OE], "How do I clean it?", ("How do I clean it?", ["F4V309WNW"])),
        (["My washing machine won't drain"], "LG F4V309WNW", ("My washing machine won't drain", ["F4V309WNW"])),
        ([OE], "My Bosch shows E18", ("My Bosch shows E18", [])),
        ([OE], "My Siemens is leaking", ("My Siemens is leaking", [])),
        ([OE], "My washer is leaking", ("My washer is leaking", [])),
        (["My dishwasher shows E02", OE], "How do I reset it?", ("How do I reset it?", [])),
    ],
    ids=["model kept", "problem kept", "another of our brands", "another brand", "brand not told", "another appliance since"],
)
def test_the_conversation_gives_what_is_missing(earlier, question, expected):
    assert complete(question, earlier) == expected  # earlier: latest first


def test_a_general_question_searches_every_manual_of_its_type(engine, mock_qdrant_client):
    result = engine.answer("How do I fill the salt of a dishwasher?")
    query_filter = mock_qdrant_client.query_points.call_args.kwargs["query_filter"]
    assert query_filter.must[0].match.any == ["BDIN38540", "BDIS35030", "DFN28R22B"]
    assert len(result["sources"]) == 3 and result["answer"].endswith("Tell me your model, and I'll look in its own manual.")


@pytest.mark.parametrize("question", ["Who are you?", "Which oven is the best?", "My Siemens is leaking"])
def test_what_no_manual_covers_gets_a_short_reply_without_source(engine, mock_ollama, question):
    mock_ollama.short[IN_A_MANUAL] = "no"
    result = engine.answer(question)
    assert result["sources"] == [] and result["refused"] is True
    assert last_call(mock_ollama) == [CHAT, f"Message: {question}\nReply:"]


def test_the_short_reply_knows_the_conversation(engine, mock_ollama):
    list(engine.stream("Thanks! What did I ask you first?", [E06]))
    system, message = last_call(mock_ollama)
    assert system == CHAT and E06[0] in message and "The user's appliance: Beko BDIS35030" in message


def test_a_follow_up_is_completed_only_if_nothing_is_found(engine, mock_ollama):
    list(engine.stream("Where do I fill the salt in it?", [E06]))  # its manual answers the user's own words
    assert REWRITE not in [call.kwargs["messages"][0]["content"] for call in mock_ollama.chat.call_args_list]
    list(engine.stream("Is that serious?", [E06]))  # it doesn't answer these
    assert last_call(mock_ollama)[1].endswith(f"Question: {mock_ollama.short[REWRITE]}")


def test_it_never_means_another_appliance(engine, mock_ollama):
    mock_ollama.short[REWRITE] = "Why does the Beko BDIS35030 leak from the door?"  # only the Bosch manual tells it
    events = list(engine.stream("Why does it leak from the door?", [E06]))
    assert events[0][1]["filter"] == ["BDIS35030"] and events[1][1] == []
    assert last_call(mock_ollama)[0] == CHAT
    for question in ("My Siemens is leaking", "My dryer is leaking", "My BDIN3854 is leaking", "My washer is leaking"):
        assert complete(question, [E06[0]]) == (question, [])  # not theirs: another brand or type, a mistyped model
        events = list(engine.stream("How do I reset it?", [E06, (question, "Which model is it?")]))
        assert events[1][1] == [] and events[-1][1]["refused"] is True  # no manual is used for it
    events = list(engine.stream("What does E18 mean?", [E06]))  # nor for a code that their own manual doesn't list
    assert events[0][1]["filter"] == ["BDIS35030"] and "the codes E02, E06" in events[-1][1]["answer"]


def test_other_manuals_can_answer_a_general_question(engine):
    events = list(engine.stream("What is a rubber seal?", [E06]))  # not in the manual of the BDIS35030
    assert len(events[0][1]["filter"]) == 13
    assert "I found nothing about this in the manual of your Beko BDIS35030" in events[-1][1]["answer"]


def test_gemma_cannot_invent_a_brand(engine, mock_ollama):
    mock_ollama.short[REWRITE] = "How often should I clean my Whirlpool WDF620?"
    list(engine.stream("How often should I do that?", [("How do I clean a dishwasher?", "Clean the filter [1].")]))
    assert last_call(mock_ollama)[1].endswith("Question: How often should I do that?")
