import asyncio
from datetime import date
from unittest.mock import AsyncMock
from uuid import UUID

from pydantic_ai.models.test import TestModel

from app.assistant.agent import build_document_agent
from app.assistant.outputs import Citation, GroundedAnswer
from app.chat.messages import extract_latest_user_text, to_assistant_parts
from app.chat.orchestrator import run_chat_turn
from app.chat.schemas import UiMessage
from app.retrieval.schemas import FusedPassage, RankedChunk

USER_ID = UUID("55555555-5555-5555-5555-555555555555")
THREAD_ID = UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")
DOC_ID = UUID("11111111-1111-1111-1111-111111111111")
CHUNK_ID = UUID("22222222-2222-2222-2222-222222222222")


def _sample_chunk() -> RankedChunk:
    return RankedChunk(
        chunk_id=CHUNK_ID,
        document_id=DOC_ID,
        chunk_index=1,
        chunk_text="AWS operating income was $24.6 billion in 2023.",
        page="36",
        section="Item 7",
        ticker="AMZN",
        company="Amazon.com, Inc.",
        filing_type="10-K",
        filing_date=date(2024, 2, 2),
        year=2023,
        source_url="https://www.sec.gov/amzn.htm",
        score=0.9,
        rank=1,
    )


def test_message_helpers_extract_text_and_serialize_citations():
    msg = UiMessage(
        id="m1",
        role="user",
        parts=[{"type": "text", "text": "How did AWS perform?"}],
    )
    assert extract_latest_user_text([msg]) == "How did AWS perform?"

    answer = GroundedAnswer(
        answer="AWS operating income was $24.6 billion.",
        citations=[
            Citation(
                chunk_id=CHUNK_ID,
                citation_index=1,
                ticker="AMZN",
                company="Amazon.com, Inc.",
                filing_type="10-K",
                filing_date=date(2024, 2, 2),
                year=2023,
                page="36",
                section="Item 7",
                source_url="https://www.sec.gov/amzn.htm",
                excerpt="AWS operating income was $24.6 billion in 2023.",
            )
        ],
    )
    parts = to_assistant_parts(answer)
    assert parts[0] == {"type": "text", "text": "AWS operating income was $24.6 billion."}
    assert parts[1]["type"] == "data-citation"
    assert parts[1]["data"]["ticker"] == "AMZN"


def test_run_chat_turn_executes_agent_and_validates_grounding():
    chunk = _sample_chunk()
    retriever = AsyncMock()
    retriever.search = AsyncMock(
        return_value=[FusedPassage(chunk=chunk, rrf_score=0.03, vector_rank=1, fts_rank=1)]
    )
    retriever.read_chunk = AsyncMock(return_value=chunk)
    retriever.read_surrounding = AsyncMock(return_value=[chunk])

    test_model = TestModel(
        call_tools=["search_filings"],
        custom_output_args={
            "answer": "AWS operating income was $24.6 billion in 2023.",
            "citations": [
                {
                    "chunk_id": str(CHUNK_ID),
                    "citation_index": 1,
                    "ticker": "AMZN",
                    "company": "Amazon.com, Inc.",
                    "filing_type": "10-K",
                    "filing_date": "2024-02-02",
                    "year": 2023,
                    "page": "36",
                    "section": "Item 7",
                    "source_url": "https://www.sec.gov/amzn.htm",
                    "excerpt": "AWS operating income was $24.6 billion in 2023.",
                }
            ],
            "insufficient_evidence": False,
        },
    )
    agent = build_document_agent(model=test_model)

    result = asyncio.run(
        run_chat_turn(
            retriever=retriever,
            user_id=USER_ID,
            thread_id=THREAD_ID,
            user_query="What was AWS operating income in 2023?",
            agent=agent,
        )
    )

    assert "24.6 billion" in result.answer
    assert len(result.citations) == 1
    assert result.citations[0].chunk_id == CHUNK_ID
