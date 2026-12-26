"""Integration tests: the three endpoints, called in memory through httpx (ASGITransport)."""

import json
import uuid

import httpx

from app.main import app

QUESTION = "What does E06 mean on my Beko BDIS35030?"


async def ask(client, **body):
    """Sends a question and returns the events of the stream, in order."""
    async with client.stream("POST", "/api/v1/chat/stream", json={"prompt": QUESTION, **body}) as response:
        assert response.status_code == 200
        assert "text/event-stream" in response.headers["content-type"]
        return [json.loads(line[5:]) async for line in response.aiter_lines() if line.startswith("data:")]


async def test_chat_stream_protocol(async_client):
    events = await ask(async_client)
    assert [event["type"] for event in events] == ["status", "sources", "status", "token", "token", "token", "done"]
    assert "".join(event["content"] for event in events if event["type"] == "token") == "The temperature sensor is faulty [1]."
    first = events[1]["citations"][0]
    assert first == {
        "chunk_id": "beko_1",
        "document_id": "beko_bdis35030.pdf",
        "appliance": "Beko BDIS35030",
        "page": 43,
        "section": "Error codes",
        "score": 0.9,
        "content": "E06: the temperature sensor is faulty.",
    }
    assert uuid.UUID(events[0]["session_id"]) and events[-1]["session_id"] == events[0]["session_id"]
    assert events[-1]["total_latency_ms"] >= events[-1]["ttft_ms"] >= 0


async def test_session_id_is_kept(async_client):
    session_id = str(uuid.uuid4())
    events = await ask(async_client, session_id=session_id)
    assert events[-1]["session_id"] == session_id


async def test_a_follow_up_uses_the_conversation(async_client, db, mock_qdrant_client):
    db.past = [("Thanks!", "You're welcome!"), (QUESTION, "The temperature sensor is faulty [1].")]  # latest first
    events = await ask(async_client, prompt="And how do I fill the salt?")
    assert events[1]["citations"][0]["appliance"] == "Beko BDIS35030"
    query_filter = mock_qdrant_client.query_points.call_args.kwargs["query_filter"]
    assert query_filter.must[0].match.any == ["BDIS35030"]
    assert db.add.call_args.args[0].prompt == "And how do I fill the salt?"  # saved as the user wrote it


async def test_unreadable_conversation_does_not_block_the_answer(async_client, db):
    db.execute.side_effect = ConnectionRefusedError
    events = await ask(async_client)
    assert events[-1]["type"] == "done"


async def test_answer_is_saved(async_client, db):
    await ask(async_client)
    message = db.add.call_args.args[0]  # the chat_messages row
    assert (message.prompt, message.answer) == (QUESTION, "The temperature sensor is faulty [1].")
    assert (message.chunk_ids, message.pages) == (["beko_1", "beko_2", "beko_3"], [43, 44, 19])
    db.commit.assert_awaited_once()


async def test_failed_save_does_not_lose_the_answer(async_client, db):
    db.commit.side_effect = ConnectionRefusedError
    events = await ask(async_client)
    assert events[-1]["type"] == "done"
    assert "message_id" not in events[-1]  # nothing saved: the site shows no thumbs


async def test_feedback_is_saved(async_client, db):
    message_id = (await ask(async_client))[-1]["message_id"]
    response = await async_client.post("/api/v1/feedback", json={"message_id": message_id, "helpful": True})
    assert response.status_code == 204
    opinion = db.merge.call_args.args[0]  # the chat_feedback row
    assert (opinion.message_id, opinion.helpful) == (7, True)


async def test_feedback_on_an_unknown_answer_gives_404(async_client, db):
    db.get.return_value = None
    response = await async_client.post("/api/v1/feedback", json={"message_id": 99, "helpful": False})
    assert response.status_code == 404
    db.merge.assert_not_called()


async def test_failure_midway_ends_with_an_error_event(async_client, mock_cross_encoder):
    mock_cross_encoder.post.return_value.raise_for_status.side_effect = httpx.HTTPError("the reranker answered 500")
    events = await ask(async_client)
    assert [event["type"] for event in events] == ["status", "error"]
    assert "reranker" not in events[-1]["message"]  # the details stay in the server's log


async def test_health_ok(async_client):
    response = await async_client.get("/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "postgresql": True,
        "qdrant": True,
        "reranker": True,
        "ollama": True,
        "engine": True,
        "chunks": 4,
    }


async def test_health_degraded_gives_503(async_client, db, mock_cross_encoder):
    db.execute.side_effect = ConnectionRefusedError
    mock_cross_encoder.get.side_effect = httpx.ConnectError("refused")
    response = await async_client.get("/health")
    assert response.status_code == 503
    health = response.json()
    assert (health["status"], health["postgresql"], health["reranker"], health["qdrant"]) == ("degraded", False, False, True)


async def test_unexpected_error_gives_a_clean_500(async_client):
    app.state.engine = None  # a bug: the route crashes
    response = await async_client.get("/health")
    assert (response.status_code, response.json()) == (500, {"detail": "Internal server error"})
