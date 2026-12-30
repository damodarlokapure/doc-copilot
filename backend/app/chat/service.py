"""Chat thread ownership, history, and atomic turn persistence."""

from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.assistant.outputs import Citation
from app.database.models.chat_messages import ChatMessage
from app.database.models.chat_threads import ChatThread
from app.database.models.message_citations import MessageCitation
from app.database.models.users import User


async def list_threads(session: AsyncSession, owner_id: UUID) -> list[ChatThread]:
    result = await session.execute(
        select(ChatThread)
        .where(ChatThread.owner_id == owner_id)
        .order_by(ChatThread.updated_at.desc(), ChatThread.id.desc())
    )
    return list(result.scalars().all())


async def create_thread(
    session: AsyncSession,
    owner_id: UUID,
    title: str | None,
) -> ChatThread:
    thread = ChatThread(owner_id=owner_id, title=title)
    async with session.begin():
        await session.execute(
            insert(User).values(id=owner_id).on_conflict_do_nothing(index_elements=[User.id])
        )
        session.add(thread)
        await session.flush()
    return thread


async def get_owned_thread(
    session: AsyncSession,
    thread_id: UUID,
    owner_id: UUID,
) -> ChatThread:
    result = await session.execute(select(ChatThread).where(ChatThread.id == thread_id))
    thread = result.scalar_one_or_none()
    if thread is None:
        raise HTTPException(status_code=404, detail="Thread not found")
    if thread.owner_id != owner_id:
        raise HTTPException(status_code=403, detail="You do not have access to this thread")
    return thread


async def delete_thread(
    session: AsyncSession,
    thread_id: UUID,
    owner_id: UUID,
) -> None:
    async with session.begin():
        thread = await get_owned_thread(session, thread_id, owner_id)
        await session.delete(thread)


async def get_thread_messages(session: AsyncSession, thread_id: UUID) -> list[ChatMessage]:
    result = await session.execute(
        select(ChatMessage)
        .where(ChatMessage.thread_id == thread_id)
        .order_by(ChatMessage.created_at, ChatMessage.role.desc(), ChatMessage.id)
    )
    return list(result.scalars().all())


def _auto_title(user_content: str, max_length: int = 50) -> str:
    cleaned = " ".join(user_content.split())
    if len(cleaned) <= max_length:
        return cleaned
    return f"{cleaned[: max_length - 1].rstrip()}…"


async def persist_turn(
    session: AsyncSession,
    thread_id: UUID,
    owner_id: UUID,
    user_content: str,
    user_parts: list[dict[str, object]],
    assistant_content: str,
    *,
    citations: list[Citation] | None = None,
    assistant_parts: list[dict[str, object]] | None = None,
) -> None:
    assistant_message_id = uuid4()
    parts_payload = assistant_parts or [{"type": "text", "text": assistant_content}]
    async with session.begin():
        thread = await get_owned_thread(session, thread_id, owner_id)
        session.add_all(
            [
                ChatMessage(
                    id=uuid4(),
                    thread_id=thread_id,
                    role="user",
                    content=user_content,
                    message_parts={"parts": user_parts},
                ),
                ChatMessage(
                    id=assistant_message_id,
                    thread_id=thread_id,
                    role="assistant",
                    content=assistant_content,
                    message_parts={"parts": parts_payload},
                ),
            ]
        )
        if citations:
            session.add_all(
                [
                    MessageCitation(
                        id=uuid4(),
                        message_id=assistant_message_id,
                        chunk_id=citation.chunk_id,
                        citation_index=citation.citation_index,
                        excerpt=citation.excerpt,
                    )
                    for citation in citations
                ]
            )
        await session.flush()
        values: dict[str, object] = {"updated_at": func.now()}
        if not thread.title or not thread.title.strip():
            values["title"] = _auto_title(user_content)
        await session.execute(
            update(ChatThread)
            .where(ChatThread.id == thread_id)
            .values(**values)
        )