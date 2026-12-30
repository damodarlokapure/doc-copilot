"""Postgres pgvector semantic search, full-text search, and passage lookup queries."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models.document_chunks import DocumentChunk
from app.database.models.source_documents import SourceDocument
from app.retrieval.schemas import RankedChunk, SearchFilters


def _apply_filters(stmt: Select[Any], filters: SearchFilters | None) -> Select[Any]:
    if filters is None:
        return stmt
    if filters.tickers:
        stmt = stmt.where(SourceDocument.ticker.in_(filters.tickers))
    if filters.years:
        stmt = stmt.where(SourceDocument.year.in_(filters.years))
    if filters.filing_types:
        stmt = stmt.where(SourceDocument.filing_type.in_(filters.filing_types))
    return stmt


def _to_ranked_chunk(
    chunk: DocumentChunk,
    document: SourceDocument,
    *,
    score: float,
    rank: int,
) -> RankedChunk:
    return RankedChunk(
        chunk_id=chunk.id,
        document_id=chunk.document_id,
        chunk_index=chunk.chunk_index,
        chunk_text=chunk.chunk_text,
        page=chunk.page,
        section=chunk.section,
        ticker=document.ticker,
        company=document.company,
        filing_type=document.filing_type,
        filing_date=document.filing_date,
        year=document.year,
        source_url=document.source_url,
        score=score,
        rank=rank,
    )


async def semantic_search(
    session: AsyncSession,
    query_embedding: list[float],
    *,
    filters: SearchFilters | None = None,
    limit: int = 30,
) -> list[RankedChunk]:
    """Return top chunks ordered by cosine similarity using pgvector."""
    if limit <= 0:
        return []

    distance = DocumentChunk.embedding.cosine_distance(query_embedding).label("distance")
    stmt = (
        select(DocumentChunk, SourceDocument, distance)
        .join(SourceDocument, DocumentChunk.document_id == SourceDocument.id)
        .where(DocumentChunk.embedding.is_not(None))
    )
    stmt = _apply_filters(stmt, filters).order_by(distance.asc()).limit(limit)

    rows = (await session.execute(stmt)).all()
    return [
        _to_ranked_chunk(
            chunk,
            document,
            score=max(0.0, 1.0 - float(dist)),
            rank=index,
        )
        for index, (chunk, document, dist) in enumerate(rows, start=1)
    ]


async def fulltext_search(
    session: AsyncSession,
    query_text: str,
    *,
    filters: SearchFilters | None = None,
    limit: int = 30,
) -> list[RankedChunk]:
    """Return top chunks matching Postgres full-text search on search_vector."""
    cleaned = query_text.strip()
    if not cleaned or limit <= 0:
        return []

    tsquery = func.websearch_to_tsquery("english", cleaned)
    rank_score = func.ts_rank_cd(DocumentChunk.search_vector, tsquery).label("rank_score")
    stmt = (
        select(DocumentChunk, SourceDocument, rank_score)
        .join(SourceDocument, DocumentChunk.document_id == SourceDocument.id)
        .where(DocumentChunk.search_vector.op("@@")(tsquery))
    )
    stmt = _apply_filters(stmt, filters).order_by(rank_score.desc()).limit(limit)

    rows = (await session.execute(stmt)).all()
    return [
        _to_ranked_chunk(
            chunk,
            document,
            score=float(score),
            rank=index,
        )
        for index, (chunk, document, score) in enumerate(rows, start=1)
    ]


async def fetch_chunk_by_id(session: AsyncSession, chunk_id: UUID) -> RankedChunk | None:
    """Fetch a single chunk and its parent filing metadata by chunk ID."""
    stmt = (
        select(DocumentChunk, SourceDocument)
        .join(SourceDocument, DocumentChunk.document_id == SourceDocument.id)
        .where(DocumentChunk.id == chunk_id)
    )
    row = (await session.execute(stmt)).first()
    if row is None:
        return None
    chunk, document = row
    return _to_ranked_chunk(chunk, document, score=1.0, rank=1)


async def fetch_surrounding_chunks(
    session: AsyncSession,
    document_id: UUID,
    chunk_index: int,
    *,
    window: int = 1,
) -> list[RankedChunk]:
    """Fetch adjacent chunks in the same filing within [chunk_index - window, chunk_index + window]."""
    if window < 0:
        raise ValueError("window must be non-negative")

    low = max(0, chunk_index - window)
    high = chunk_index + window
    stmt = (
        select(DocumentChunk, SourceDocument)
        .join(SourceDocument, DocumentChunk.document_id == SourceDocument.id)
        .where(
            DocumentChunk.document_id == document_id,
            DocumentChunk.chunk_index >= low,
            DocumentChunk.chunk_index <= high,
        )
        .order_by(DocumentChunk.chunk_index.asc())
    )
    rows = (await session.execute(stmt)).all()
    return [
        _to_ranked_chunk(chunk, document, score=1.0, rank=index)
        for index, (chunk, document) in enumerate(rows, start=1)
    ]
