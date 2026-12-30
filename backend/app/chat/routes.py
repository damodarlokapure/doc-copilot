"""Authenticated chat thread and streaming endpoints."""

import asyncio
from collections.abc import AsyncIterator
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
import structlog
from supabase_auth.types import User

from app.assistant.outputs import GroundedAnswer
from app.auth.dependencies import get_current_user
from app.chat import service
from app.chat.messages import extract_latest_user_text, to_assistant_parts
from app.chat.orchestrator import run_chat_turn
from app.chat.schemas import MessageRead, StreamRequest, ThreadCreate, ThreadDetail, ThreadRead
from app.chat.streaming import sse_event, stream_error_events, stream_grounded_events
from app.database.models.chat_threads import ChatThread
from app.database.session import get_db_session, session_factory
from app.grounding.validator import GroundingError
from app.retrieval.retriever import DocumentRetriever

router = APIRouter(prefix="/chat", tags=["chat"])
logger = structlog.get_logger(__name__)
CurrentUser = Annotated[User, Depends(get_current_user)]
DatabaseSession = Annotated[AsyncSession, Depends(get_db_session)]


def _owner_uuid(user: User) -> UUID:
    return UUID(user.id)


@router.get("/threads", response_model=list[ThreadRead])
async def read_threads(user: CurrentUser, session: DatabaseSession) -> list[ChatThread]:
    return await service.list_threads(session, _owner_uuid(user))


@router.post("/threads", response_model=ThreadRead, status_code=201)
async def create_thread(
    payload: ThreadCreate,
    user: CurrentUser,
    session: DatabaseSession,
) -> ChatThread:
    return await service.create_thread(session, _owner_uuid(user), payload.title)


@router.delete("/threads/{thread_id}", status_code=204)
async def delete_thread(
    thread_id: UUID,
    user: CurrentUser,
    session: DatabaseSession,
) -> None:
    await service.delete_thread(session, thread_id, _owner_uuid(user))


@router.get("/threads/{thread_id}", response_model=ThreadDetail)
async def read_thread(
    thread_id: UUID,
    user: CurrentUser,
    session: DatabaseSession,
) -> ThreadDetail:
    thread = await service.get_owned_thread(session, thread_id, _owner_uuid(user))
    messages = await service.get_thread_messages(session, thread_id)
    return ThreadDetail.model_validate(
        {
            **ThreadRead.model_validate(thread).model_dump(),
            "messages": [
                MessageRead(
                    id=message.id,
                    role=message.role,
                    content=message.content,
                    created_at=message.created_at,
                    parts=(message.message_parts or {}).get("parts", []),
                )
                for message in messages
            ],
        }
    )


@router.post("/stream")
async def stream_chat(
    payload: StreamRequest,
    request: Request,
    user: CurrentUser,
    session: DatabaseSession,
) -> StreamingResponse:
    owner_id = _owner_uuid(user)
    await service.get_owned_thread(session, payload.thread_id, owner_id)
    await session.rollback()

    user_content = extract_latest_user_text(payload.messages)
    latest_parts = payload.messages[-1].parts
    assistant_message_id = str(uuid4())
    embedder = getattr(request.app.state, "embedder", None)
    retriever = DocumentRetriever(session_factory=session_factory, embedder=embedder)

    async def events() -> AsyncIterator[str]:
        queue: asyncio.Queue[dict[str, object] | None] = asyncio.Queue()

        async def push_status(stage: str, label: str) -> None:
            await queue.put({"type": "data-status", "data": {"stage": stage, "label": label}})

        async def run_turn() -> GroundedAnswer:
            try:
                return await run_chat_turn(
                    retriever=retriever,
                    user_id=owner_id,
                    thread_id=payload.thread_id,
                    user_query=user_content,
                    on_status=push_status,
                )
            finally:
                await queue.put(None)

        yield sse_event({"type": "start", "messageId": assistant_message_id})
        task = asyncio.create_task(run_turn())

        while True:
            event = await queue.get()
            if event is None:
                break
            yield sse_event(event)

        try:
            answer = await task
            yield sse_event(
                {
                    "type": "data-status",
                    "data": {"stage": "saving", "label": "Saving response and citations..."},
                }
            )
            await session.rollback()
            await service.persist_turn(
                session,
                payload.thread_id,
                owner_id,
                user_content,
                latest_parts,
                answer.answer,
                citations=answer.citations,
                assistant_parts=to_assistant_parts(answer),
            )
        except GroundingError as exc:
            logger.warning(
                "chat_turn_grounding_failed",
                thread_id=str(payload.thread_id),
                user_id=str(owner_id),
                error=str(exc),
            )
            async for chunk in stream_error_events(f"Grounding validation failed: {exc}"):
                yield chunk
            return
        except SQLAlchemyError as exc:
            logger.exception(
                "chat_turn_db_error",
                thread_id=str(payload.thread_id),
                user_id=str(owner_id),
                error=repr(exc),
            )
            async for chunk in stream_error_events("Unable to save the completed response."):
                yield chunk
            return
        except Exception as exc:
            logger.exception(
                "chat_turn_generation_error",
                thread_id=str(payload.thread_id),
                user_id=str(owner_id),
                error=repr(exc),
            )
            async for chunk in stream_error_events("Unable to generate a grounded response."):
                yield chunk
            return

        logger.info(
            "chat_turn_completed",
            thread_id=str(payload.thread_id),
            user_id=str(owner_id),
            citation_count=len(answer.citations),
            insufficient_evidence=answer.insufficient_evidence,
        )

        async for chunk in stream_grounded_events(assistant_message_id, answer, emit_start=False):
            yield chunk

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "x-vercel-ai-ui-message-stream": "v1",
        },
    )