"""Grounding validator ensuring every citation maps to a retrieved passage."""

from __future__ import annotations

from collections.abc import Mapping
from uuid import UUID

from app.assistant.outputs import Citation, GroundedAnswer
from app.retrieval.schemas import RankedChunk


class GroundingError(ValueError):
    """Raised when an assistant answer violates the citation grounding contract."""


class GroundingValidator:
    """Validates and normalizes GroundedAnswer citations against retrieved chunks."""

    def validate(
        self,
        answer: GroundedAnswer,
        retrieved_chunks: Mapping[UUID, RankedChunk],
    ) -> GroundedAnswer:
        if not answer.answer.strip():
            raise GroundingError("Assistant answer cannot be empty.")

        if not answer.insufficient_evidence and not answer.citations:
            raise GroundingError(
                "Grounded answer must include at least one citation unless insufficient_evidence is True."
            )

        normalized_citations: list[Citation] = []
        for idx, citation in enumerate(answer.citations, start=1):
            source = retrieved_chunks.get(citation.chunk_id)
            if source is None:
                raise GroundingError(
                    f"Citation references unretrieved chunk_id={citation.chunk_id}"
                )

            excerpt = citation.excerpt.strip() or source.chunk_text[:280].strip()
            normalized_citations.append(
                Citation(
                    chunk_id=source.chunk_id,
                    citation_index=idx,
                    ticker=source.ticker,
                    company=source.company,
                    filing_type=source.filing_type,
                    filing_date=source.filing_date,
                    year=source.year,
                    page=source.page,
                    section=source.section,
                    source_url=source.source_url,
                    excerpt=excerpt,
                )
            )

        return GroundedAnswer(
            answer=answer.answer.strip(),
            citations=normalized_citations,
            insufficient_evidence=answer.insufficient_evidence,
        )
