"""AI SDK v1 Server-Sent Events streaming helpers."""

import json
from collections.abc import AsyncIterator

from app.assistant.outputs import GroundedAnswer
from app.chat.messages import to_citation_parts


def sse_event(event: dict[str, object]) -> str:
    return f"data: {json.dumps(event, separators=(',', ':'))}\n\n"


async def stream_grounded_events(
    message_id: str,
    answer: GroundedAnswer,
    *,
    chunk_size: int = 32,
    emit_start: bool = True,
) -> AsyncIterator[str]:
    """Emit AI SDK-compatible text deltas and citation data parts."""
    if emit_start:
        yield sse_event({"type": "start", "messageId": message_id})
    yield sse_event({"type": "text-start", "id": message_id})

    text = answer.answer
    for start in range(0, len(text), chunk_size):
        yield sse_event(
            {
                "type": "text-delta",
                "id": message_id,
                "delta": text[start : start + chunk_size],
            }
        )

    for part in to_citation_parts(answer.citations):
        yield sse_event(part)

    yield sse_event({"type": "text-end", "id": message_id})
    yield sse_event({"type": "finish", "finishReason": "stop"})
    yield "data: [DONE]\n\n"


async def stream_error_events(error_text: str) -> AsyncIterator[str]:
    """Emit a single AI SDK error event."""
    yield sse_event({"type": "error", "errorText": error_text})
