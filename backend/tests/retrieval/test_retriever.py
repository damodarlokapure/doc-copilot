import asyncio
from contextlib import asynccontextmanager
from datetime import date
from unittest.mock import AsyncMock
from uuid import UUID

import pytest

from app.retrieval import retriever as retriever_module
from app.retrieval.retriever import DocumentRetriever
from app.retrieval.schemas import RankedChunk, SearchFilters

DOC_ID = UUID("11111111-1111-1111-1111-111111111111")


def _ranked(suffix: str, chunk_index: int, rank: int = 1) -> RankedChunk:
    return RankedChunk(
        chunk_id=UUID(f"00000000-0000-0000-0000-00000000000{suffix}"),
        document_id=DOC_ID,
        chunk_index=chunk_index,
        chunk_text=f"Chunk {chunk_index}",
        page="23",
        section="Item 7",
        ticker="AAPL",
        company="Apple Inc.",
        filing_type="10-K",
        filing_date=date(2025, 10, 31),
        year=2025,
        source_url="https://www.sec.gov/aapl.htm",
        score=1.0 / rank,
        rank=rank,
    )


class _FakeEmbedder:
    def __init__(self) -> None:
        self.queries: list[str] = []

    async def embed_query(self, text: str) -> list[float]:
        self.queries.append(text)
        return [0.05] * 384


def _fake_session_factory():
    @asynccontextmanager
    async def factory():
        yield AsyncMock()

    return factory


def test_retriever_requires_session_or_factory():
    with pytest.raises(ValueError, match="session_factory or session"):
        DocumentRetriever()


def test_retriever_search_fuses_and_expands_neighbors(monkeypatch):
    embedder = _FakeEmbedder()
    target = _ranked("2", chunk_index=5, rank=1)
    prev_neighbor = _ranked("1", chunk_index=4, rank=1)
    next_neighbor = _ranked("3", chunk_index=6, rank=3)

    monkeypatch.setattr(
        retriever_module,
        "semantic_search",
        AsyncMock(return_value=[target]),
    )
    monkeypatch.setattr(
        retriever_module,
        "fulltext_search",
        AsyncMock(return_value=[target]),
    )
    monkeypatch.setattr(
        retriever_module,
        "fetch_surrounding_chunks",
        AsyncMock(return_value=[prev_neighbor, target, next_neighbor]),
    )

    retriever = DocumentRetriever(
        session_factory=_fake_session_factory(),
        embedder=embedder,
    )
    results = asyncio.run(
        retriever.search(
            "Apple Services revenue",
            filters=SearchFilters(tickers=["AAPL"]),
            top_k=5,
            include_neighbors=True,
        )
    )

    assert embedder.queries == ["Apple Services revenue"]
    assert len(results) == 1
    assert results[0].chunk.chunk_id == target.chunk_id
    assert [n.chunk_index for n in results[0].neighbor_chunks] == [4, 6]


def test_retriever_blank_query_returns_empty_without_embedding():
    embedder = _FakeEmbedder()
    retriever = DocumentRetriever(session=AsyncMock(), embedder=embedder)

    assert asyncio.run(retriever.search("   ")) == []
    assert embedder.queries == []
