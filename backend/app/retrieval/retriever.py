"""High-level hybrid retriever orchestrating embeddings, dual search, RRF, and neighbors."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.retrieval.embeddings import LocalMiniLMEmbedder, QueryEmbedder
from app.retrieval.fusion import reciprocal_rank_fusion
from app.retrieval.queries import (
    fetch_chunk_by_id,
    fetch_surrounding_chunks,
    fulltext_search,
    semantic_search,
)
from app.retrieval.schemas import FusedPassage, RankedChunk, SearchFilters


class DocumentRetriever:
    """Hybrid pgvector + Postgres full-text retriever with RRF fusion and neighbor expansion."""

    def __init__(
        self,
        *,
        session_factory: async_sessionmaker[AsyncSession] | None = None,
        session: AsyncSession | None = None,
        embedder: QueryEmbedder | None = None,
    ) -> None:
        if session_factory is None and session is None:
            raise ValueError("Either session_factory or session must be provided")
        self._session_factory = session_factory
        self._session = session
        self._embedder = embedder or LocalMiniLMEmbedder()

    @asynccontextmanager
    async def _acquire_session(self) -> AsyncIterator[AsyncSession]:
        if self._session is not None:
            yield self._session
            return
        assert self._session_factory is not None
        async with self._session_factory() as session:
            yield session

    async def search(
        self,
        query: str,
        *,
        filters: SearchFilters | None = None,
        top_k: int = 8,
        candidate_k: int = 30,
        rrf_k: int = 60,
        include_neighbors: bool = False,
        neighbor_window: int = 1,
    ) -> list[FusedPassage]:
        """Run hybrid retrieval for a natural-language query."""
        cleaned = query.strip()
        if not cleaned or top_k <= 0:
            return []

        query_embedding = await self._embedder.embed_query(cleaned)

        if self._session_factory is not None and self._session is None:
            async def run_semantic() -> list[RankedChunk]:
                async with self._acquire_session() as session:
                    return await semantic_search(
                        session,
                        query_embedding,
                        filters=filters,
                        limit=candidate_k,
                    )

            async def run_fulltext() -> list[RankedChunk]:
                async with self._acquire_session() as session:
                    return await fulltext_search(
                        session,
                        cleaned,
                        filters=filters,
                        limit=candidate_k,
                    )

            semantic_results, fulltext_results = await asyncio.gather(
                run_semantic(),
                run_fulltext(),
            )
        else:
            async with self._acquire_session() as session:
                semantic_results = await semantic_search(
                    session,
                    query_embedding,
                    filters=filters,
                    limit=candidate_k,
                )
                fulltext_results = await fulltext_search(
                    session,
                    cleaned,
                    filters=filters,
                    limit=candidate_k,
                )

        fused = reciprocal_rank_fusion(
            semantic_results,
            fulltext_results,
            k=rrf_k,
            top_n=top_k,
        )

        if include_neighbors and fused:
            async with self._acquire_session() as session:
                for passage in fused:
                    surrounding = await fetch_surrounding_chunks(
                        session,
                        passage.chunk.document_id,
                        passage.chunk.chunk_index,
                        window=neighbor_window,
                    )
                    passage.neighbor_chunks = [
                        item
                        for item in surrounding
                        if item.chunk_index != passage.chunk.chunk_index
                    ]

        return fused

    async def read_chunk(self, chunk_id: UUID) -> RankedChunk | None:
        """Fetch a single chunk by ID with filing metadata."""
        async with self._acquire_session() as session:
            return await fetch_chunk_by_id(session, chunk_id)

    async def read_surrounding(
        self,
        document_id: UUID,
        chunk_index: int,
        *,
        window: int = 1,
    ) -> list[RankedChunk]:
        """Fetch surrounding chunks in the same filing around chunk_index."""
        async with self._acquire_session() as session:
            return await fetch_surrounding_chunks(
                session,
                document_id,
                chunk_index,
                window=window,
            )
