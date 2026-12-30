import asyncio
from datetime import date
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import UUID

import pytest
from sqlalchemy.dialects import postgresql

from app.database.models.document_chunks import DocumentChunk
from app.database.models.source_documents import SourceDocument
from app.retrieval.queries import (
    fetch_chunk_by_id,
    fetch_surrounding_chunks,
    fulltext_search,
    semantic_search,
)
from app.retrieval.schemas import SearchFilters

DOC_ID = UUID("11111111-1111-1111-1111-111111111111")
CHUNK_ID = UUID("22222222-2222-2222-2222-222222222222")


def _sample_models(chunk_index: int = 5) -> tuple[DocumentChunk, SourceDocument]:
    doc = SourceDocument(
        id=DOC_ID,
        ticker="AAPL",
        company="Apple Inc.",
        filing_type="10-K",
        filing_date=date(2025, 10, 31),
        year=2025,
        source_url="https://www.sec.gov/aapl.htm",
        normalized_markdown="Item 7",
    )
    chunk = DocumentChunk(
        id=CHUNK_ID,
        document_id=DOC_ID,
        chunk_index=chunk_index,
        chunk_text="iPhone net sales were $201.2 billion.",
        page="23",
        section="Item 7. MD&A",
        token_count=12,
        metadata_={"ticker": "AAPL"},
    )
    return chunk, doc


def _mock_session(rows: list[tuple[object, ...]]) -> AsyncMock:
    result = SimpleNamespace(
        all=lambda: rows,
        first=lambda: rows[0] if rows else None,
    )
    return AsyncMock(execute=AsyncMock(return_value=result))


def test_semantic_search_builds_pgvector_query_with_filters():
    chunk, doc = _sample_models()
    session = _mock_session([(chunk, doc, 0.12)])
    filters = SearchFilters(tickers=["aapl"], years=[2025], filing_types=["10-k"])

    results = asyncio.run(
        semantic_search(
            session,
            [0.1] * 384,
            filters=filters,
            limit=10,
        )
    )

    assert len(results) == 1
    assert results[0].ticker == "AAPL"
    assert results[0].score == pytest.approx(0.88)
    assert results[0].rank == 1

    stmt = session.execute.call_args.args[0]
    sql = str(stmt.compile(dialect=postgresql.dialect()))
    assert "<=>" in sql
    assert "source_documents.ticker IN" in sql
    assert "source_documents.year IN" in sql
    assert "source_documents.filing_type IN" in sql


def test_fulltext_search_uses_websearch_to_tsquery_and_skips_blank():
    chunk, doc = _sample_models()
    session = _mock_session([(chunk, doc, 0.42)])

    blank = asyncio.run(fulltext_search(session, "   "))
    assert blank == []
    session.execute.assert_not_called()

    results = asyncio.run(fulltext_search(session, "iPhone net sales", limit=5))
    assert len(results) == 1
    assert results[0].score == pytest.approx(0.42)
    assert results[0].rank == 1

    stmt = session.execute.call_args.args[0]
    sql = str(stmt.compile(dialect=postgresql.dialect()))
    assert "websearch_to_tsquery" in sql
    assert "ts_rank_cd" in sql


def test_fetch_chunk_and_surrounding_chunks():
    chunk, doc = _sample_models(chunk_index=5)
    session = _mock_session([(chunk, doc)])

    found = asyncio.run(fetch_chunk_by_id(session, CHUNK_ID))
    assert found is not None
    assert found.chunk_id == CHUNK_ID

    missing_session = _mock_session([])
    assert asyncio.run(fetch_chunk_by_id(missing_session, CHUNK_ID)) is None

    neighbors = asyncio.run(fetch_surrounding_chunks(session, DOC_ID, 5, window=1))
    assert len(neighbors) == 1
    stmt = session.execute.call_args.args[0]
    sql = str(stmt.compile(dialect=postgresql.dialect()))
    assert "document_chunks.chunk_index >=" in sql
    assert "document_chunks.chunk_index <=" in sql
