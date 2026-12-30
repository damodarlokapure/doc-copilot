from datetime import date
from uuid import UUID

import pytest

from app.assistant.outputs import Citation, GroundedAnswer
from app.grounding.validator import GroundingError, GroundingValidator
from app.retrieval.schemas import RankedChunk

DOC_ID = UUID("11111111-1111-1111-1111-111111111111")
CHUNK_ID = UUID("22222222-2222-2222-2222-222222222222")
OTHER_CHUNK_ID = UUID("33333333-3333-3333-3333-333333333333")


def _retrieved_chunk() -> RankedChunk:
    return RankedChunk(
        chunk_id=CHUNK_ID,
        document_id=DOC_ID,
        chunk_index=4,
        chunk_text="iPhone net sales were $201.2 billion in fiscal 2025.",
        page="23",
        section="Item 7. MD&A",
        ticker="AAPL",
        company="Apple Inc.",
        filing_type="10-K",
        filing_date=date(2025, 10, 31),
        year=2025,
        source_url="https://www.sec.gov/aapl.htm",
        score=0.95,
        rank=1,
    )


def _citation(chunk_id: UUID = CHUNK_ID) -> Citation:
    return Citation(
        chunk_id=chunk_id,
        citation_index=1,
        ticker="WRONG",
        company="Wrong Co",
        filing_type="10-Q",
        filing_date=date(2020, 1, 1),
        year=2020,
        page="99",
        section="Wrong",
        source_url="https://example.com",
        excerpt="iPhone net sales were $201.2 billion in fiscal 2025.",
    )


def test_validator_normalizes_verified_citation_metadata():
    validator = GroundingValidator()
    chunk = _retrieved_chunk()
    answer = GroundedAnswer(
        answer="iPhone net sales were $201.2 billion.",
        citations=[_citation(CHUNK_ID)],
    )

    validated = validator.validate(answer, {CHUNK_ID: chunk})

    assert len(validated.citations) == 1
    c = validated.citations[0]
    assert c.ticker == "AAPL"
    assert c.company == "Apple Inc."
    assert c.filing_type == "10-K"
    assert c.year == 2025
    assert c.page == "23"


def test_validator_rejects_unretrieved_chunk_id():
    validator = GroundingValidator()
    chunk = _retrieved_chunk()
    answer = GroundedAnswer(
        answer="Unsupported claim.",
        citations=[_citation(OTHER_CHUNK_ID)],
    )

    with pytest.raises(GroundingError, match="unretrieved chunk_id"):
        validator.validate(answer, {CHUNK_ID: chunk})


def test_validator_requires_citations_unless_insufficient_evidence():
    validator = GroundingValidator()

    with pytest.raises(GroundingError, match="at least one citation"):
        validator.validate(GroundedAnswer(answer="Claim without citation."), {})

    insufficient = validator.validate(
        GroundedAnswer(
            answer="The corpus does not contain enough evidence.",
            insufficient_evidence=True,
        ),
        {},
    )
    assert insufficient.insufficient_evidence is True
