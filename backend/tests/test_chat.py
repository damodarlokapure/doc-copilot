from datetime import UTC, datetime
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import UUID

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.assistant.outputs import GroundedAnswer
from app.auth.dependencies import get_current_user
from app.chat import routes as chat_routes
from app.chat import service
from app.database.models.chat_threads import ChatThread
from app.database.session import get_db_session
from app.main import app

USER_ID = UUID("55555555-5555-5555-5555-555555555555")
THREAD_ID = UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")


@pytest.fixture
def client():
    async def current_user():
        return SimpleNamespace(id=str(USER_ID))

    async def db_session():
        yield SimpleNamespace(rollback=AsyncMock())

    app.dependency_overrides[get_current_user] = current_user
    app.dependency_overrides[get_db_session] = db_session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def make_thread(owner_id: UUID = USER_ID) -> ChatThread:
    return ChatThread(
        id=THREAD_ID,
        owner_id=owner_id,
        title="Test thread",
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )


def test_list_create_and_load_threads(client, monkeypatch):
    thread = make_thread()
    monkeypatch.setattr(service, "list_threads", AsyncMock(return_value=[thread]))
    monkeypatch.setattr(service, "create_thread", AsyncMock(return_value=thread))
    monkeypatch.setattr(service, "get_owned_thread", AsyncMock(return_value=thread))
    monkeypatch.setattr(service, "get_thread_messages", AsyncMock(return_value=[]))

    listed = client.get("/chat/threads")
    created = client.post("/chat/threads", json={"title": "Test thread"})
    loaded = client.get(f"/chat/threads/{THREAD_ID}")

    assert listed.status_code == 200
    assert listed.json()[0]["id"] == str(THREAD_ID)
    assert created.status_code == 201
    assert created.json()["title"] == "Test thread"
    assert loaded.status_code == 200
    assert loaded.json()["messages"] == []


def test_thread_access_returns_403_for_another_owner(client, monkeypatch):
    monkeypatch.setattr(
        service,
        "get_owned_thread",
        AsyncMock(side_effect=HTTPException(status_code=403, detail="forbidden")),
    )

    response = client.get(f"/chat/threads/{THREAD_ID}")

    assert response.status_code == 403


def test_unknown_thread_returns_404(client, monkeypatch):
    monkeypatch.setattr(
        service,
        "get_owned_thread",
        AsyncMock(side_effect=HTTPException(status_code=404, detail="Thread not found")),
    )

    response = client.get(f"/chat/threads/{THREAD_ID}")

    assert response.status_code == 404


def test_stream_emits_ai_sdk_events_and_persists_both_messages(client, monkeypatch):
    monkeypatch.setattr(service, "get_owned_thread", AsyncMock(return_value=make_thread()))
    persist = AsyncMock()
    monkeypatch.setattr(service, "persist_turn", persist)
    monkeypatch.setattr(
        chat_routes,
        "run_chat_turn",
        AsyncMock(
            return_value=GroundedAnswer(
                answer="Apple iPhone net sales were $201.2 billion.",
                insufficient_evidence=True,
            )
        ),
    )

    response = client.post(
        "/chat/stream",
        json={
            "threadId": str(THREAD_ID),
            "messages": [
                {"id": "u1", "role": "user", "parts": [{"type": "text", "text": "Hello"}]}
            ],
        },
    )

    assert response.status_code == 200
    assert response.headers["x-vercel-ai-ui-message-stream"] == "v1"
    assert '"type":"text-delta"' in response.text
    assert '"type":"finish"' in response.text
    assert "data: [DONE]" in response.text
    persist.assert_awaited_once()
    assert persist.await_args.args[1:] == (
        THREAD_ID,
        USER_ID,
        "Hello",
        [{"type": "text", "text": "Hello"}],
        "Apple iPhone net sales were $201.2 billion.",
    )


def test_stream_checks_thread_ownership_before_streaming(client, monkeypatch):
    monkeypatch.setattr(
        service,
        "get_owned_thread",
        AsyncMock(side_effect=HTTPException(status_code=403, detail="forbidden")),
    )
    persist = AsyncMock()
    monkeypatch.setattr(service, "persist_turn", persist)

    response = client.post(
        "/chat/stream",
        json={
            "threadId": str(THREAD_ID),
            "messages": [{"id": "u1", "role": "user", "parts": [{"type": "text", "text": "Hi"}]}],
        },
    )

    assert response.status_code == 403
    persist.assert_not_awaited()


@pytest.mark.parametrize(
    "messages",
    [
        [],
        [{"id": "a1", "role": "assistant", "parts": [{"type": "text", "text": "No"}]}],
        [{"id": "u1", "role": "user", "parts": [{"type": "image", "url": "x"}]}],
    ],
)
def test_stream_rejects_invalid_latest_message(client, monkeypatch, messages):
    monkeypatch.setattr(service, "get_owned_thread", AsyncMock(return_value=make_thread()))

    response = client.post("/chat/stream", json={"threadId": str(THREAD_ID), "messages": messages})

    assert response.status_code == 422


def test_turn_messages_share_one_transaction_and_failure_rolls_back():
    owner_id = USER_ID
    thread = make_thread(owner_id)
    context = AsyncMock()
    context.__aenter__.return_value = None
    context.__aexit__.return_value = False
    session = SimpleNamespace(
        begin=lambda: context,
        execute=AsyncMock(return_value=SimpleNamespace(scalar_one_or_none=lambda: thread)),
        add_all=lambda messages: setattr(session, "messages", messages),
        flush=AsyncMock(side_effect=SQLAlchemyError("failed insert")),
    )

    async def persist() -> None:
        with pytest.raises(SQLAlchemyError):
            await service.persist_turn(
                session,
                THREAD_ID,
                owner_id,
                "Question",
                [{"type": "text", "text": "Question"}],
                "Answer",
            )

    asyncio.run(persist())

    context.__aexit__.assert_awaited_once()
    assert context.__aexit__.await_args.args[0] is SQLAlchemyError
    assert [message.role for message in session.messages] == ["user", "assistant"]
