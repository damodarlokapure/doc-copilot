"""Typed output schemas for the Document Copilot PydanticAI agent."""

from datetime import date
from uuid import UUID

from pydantic import BaseModel, Field


class Citation(BaseModel):
    """A verified citation pointing to a retrieved SEC filing chunk."""

    chunk_id: UUID
    citation_index: int = Field(ge=1)
    ticker: str
    company: str
    filing_type: str
    filing_date: date
    year: int
    page: str | None = None
    section: str | None = None
    source_url: str
    excerpt: str = Field(min_length=1)


class SourcePassage(BaseModel):
    """Underlying passage metadata exposed to the UI."""

    chunk_id: UUID
    document_id: UUID
    chunk_index: int
    ticker: str
    company: str
    filing_type: str
    filing_date: date
    year: int
    page: str | None = None
    section: str | None = None
    source_url: str
    chunk_text: str


class GroundedAnswer(BaseModel):
    """Structured agent output enforced by the grounding validator."""

    answer: str
    citations: list[Citation] = Field(default_factory=list)
    insufficient_evidence: bool = False
