"""Typed schemas for hybrid retrieval over SEC filing chunks."""

from datetime import date
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class SearchFilters(BaseModel):
    """Optional metadata filters pushed down to semantic and full-text queries."""

    tickers: list[str] | None = None
    years: list[int] | None = None
    filing_types: list[str] | None = None

    @field_validator("tickers", mode="before")
    @classmethod
    def normalize_tickers(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        cleaned = [item.strip().upper() for item in value if item and item.strip()]
        return cleaned or None

    @field_validator("filing_types", mode="before")
    @classmethod
    def normalize_filing_types(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        cleaned = [item.strip().upper() for item in value if item and item.strip()]
        return cleaned or None


class RankedChunk(BaseModel):
    """A single chunk returned by semantic search, full-text search, or neighbor lookup."""

    chunk_id: UUID
    document_id: UUID
    chunk_index: int
    chunk_text: str
    page: str | None = None
    section: str | None = None
    ticker: str
    company: str
    filing_type: str
    filing_date: date
    year: int
    source_url: str
    score: float = 0.0
    rank: int = 0


class FusedPassage(BaseModel):
    """A retrieved passage after Reciprocal Rank Fusion and optional neighbor expansion."""

    chunk: RankedChunk
    rrf_score: float
    vector_rank: int | None = None
    fts_rank: int | None = None
    neighbor_chunks: list[RankedChunk] = Field(default_factory=list)
