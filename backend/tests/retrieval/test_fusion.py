from datetime import date
from uuid import UUID

import pytest

from app.retrieval.fusion import reciprocal_rank_fusion
from app.retrieval.schemas import RankedChunk

DOC_ID = UUID("11111111-1111-1111-1111-111111111111")


def _chunk(suffix: str, chunk_index: int, rank: int) -> RankedChunk:
    return RankedChunk(
        chunk_id=UUID(f"00000000-0000-0000-0000-00000000000{suffix}"),
        document_id=DOC_ID,
        chunk_index=chunk_index,
        chunk_text=f"Passage {suffix}",
        page="23",
        section="Item 7",
        ticker="AAPL",
        company="Apple Inc.",
        filing_type="10-K",
        filing_date=date(2025, 10, 31),
        year=2025,
        source_url="https://www.sec.gov/example.htm",
        score=1.0 / rank,
        rank=rank,
    )


def test_rrf_boosts_chunks_present_in_both_lists():
    a_sem = _chunk("1", 0, rank=2)
    b_sem = _chunk("2", 1, rank=1)
    a_fts = _chunk("1", 0, rank=1)
    c_fts = _chunk("3", 2, rank=2)

    fused = reciprocal_rank_fusion([b_sem, a_sem], [a_fts, c_fts], k=60, top_n=3)

    assert [item.chunk.chunk_id for item in fused] == [
        a_sem.chunk_id,
        b_sem.chunk_id,
        c_fts.chunk_id,
    ]
    assert fused[0].vector_rank == 2
    assert fused[0].fts_rank == 1
    assert fused[0].rrf_score == pytest.approx(1.0 / 62 + 1.0 / 61)
    assert fused[1].vector_rank == 1
    assert fused[1].fts_rank is None
    assert fused[2].vector_rank is None
    assert fused[2].fts_rank == 2


def test_rrf_respects_top_n_and_handles_empty_inputs():
    items = [_chunk(str(i), i, rank=i) for i in range(1, 5)]

    assert reciprocal_rank_fusion([], [], k=60, top_n=5) == []
    assert reciprocal_rank_fusion(items, [], k=60, top_n=0) == []

    truncated = reciprocal_rank_fusion(items, [], k=60, top_n=2)
    assert len(truncated) == 2
    assert [item.chunk.chunk_index for item in truncated] == [1, 2]


def test_rrf_rejects_non_positive_k():
    with pytest.raises(ValueError, match="positive"):
        reciprocal_rank_fusion([], [], k=0)
