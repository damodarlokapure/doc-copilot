"""AI SDK UI message conversion helpers."""

from fastapi import HTTPException

from app.assistant.outputs import Citation, GroundedAnswer
from app.chat.schemas import UiMessage


def extract_latest_user_text(messages: list[UiMessage]) -> str:
    """Validate that the latest message is a non-empty user message and return its text."""
    latest = messages[-1]
    if latest.role != "user":
        raise HTTPException(status_code=422, detail="The latest message must be from the user")

    text = "".join(
        part["text"]
        for part in latest.parts
        if part.get("type") == "text" and isinstance(part.get("text"), str)
    )
    if not text.strip():
        raise HTTPException(status_code=422, detail="The latest user message must contain text")
    return text


def to_citation_parts(citations: list[Citation]) -> list[dict[str, object]]:
    """Convert verified citations into AI SDK-compatible data-citation parts."""
    return [
        {
            "type": "data-citation",
            "data": {
                "chunkId": str(citation.chunk_id),
                "citationIndex": citation.citation_index,
                "ticker": citation.ticker,
                "company": citation.company,
                "filingType": citation.filing_type,
                "filingDate": citation.filing_date.isoformat(),
                "year": citation.year,
                "page": citation.page,
                "section": citation.section,
                "sourceUrl": citation.source_url,
                "excerpt": citation.excerpt,
            },
        }
        for citation in citations
    ]


def to_assistant_parts(answer: GroundedAnswer) -> list[dict[str, object]]:
    """Build persisted assistant message_parts combining text and citation parts."""
    return [
        {"type": "text", "text": answer.answer},
        *to_citation_parts(answer.citations),
    ]
