import asyncio
import sys

import pytest

from app.database.session import engine, session_factory
from app.retrieval.embeddings import LocalMiniLMEmbedder
from app.retrieval.retriever import DocumentRetriever
from app.retrieval.schemas import SearchFilters


@pytest.mark.integration
def test_hybrid_search_returns_relevant_sec_passages():
    async def run() -> None:
        retriever = DocumentRetriever(
            session_factory=session_factory,
            embedder=LocalMiniLMEmbedder(),
        )

        apple_results = await retriever.search(
            "iPhone Services Mac iPad Wearables net sales",
            filters=SearchFilters(tickers=["AAPL"], years=[2025]),
            top_k=5,
            include_neighbors=True,
        )
        assert apple_results
        assert all(item.chunk.ticker == "AAPL" for item in apple_results)
        assert any(
            "iPhone" in item.chunk.chunk_text or "Services" in item.chunk.chunk_text
            for item in apple_results
        )

        aws_results = await retriever.search(
            "AWS operating income North America International",
            filters=SearchFilters(tickers=["AMZN"]),
            top_k=5,
        )
        assert aws_results
        assert all(item.chunk.ticker == "AMZN" for item in aws_results)
        assert any("AWS" in item.chunk.chunk_text for item in aws_results)

        nvda_results = await retriever.search(
            "Data Center demand drivers customer concentration supply constraints",
            filters=SearchFilters(tickers=["NVDA"]),
            top_k=5,
        )
        assert nvda_results
        assert all(item.chunk.ticker == "NVDA" for item in nvda_results)

    async def main() -> None:
        try:
            await run()
        finally:
            await engine.dispose()

    if sys.platform == "win32":
        asyncio.run(main(), loop_factory=asyncio.SelectorEventLoop)
    else:
        asyncio.run(main())
