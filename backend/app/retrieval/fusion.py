"""Reciprocal Rank Fusion (RRF) for combining semantic and full-text rankings."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from app.retrieval.schemas import FusedPassage, RankedChunk


def reciprocal_rank_fusion(
    semantic_results: Sequence[RankedChunk],
    fulltext_results: Sequence[RankedChunk],
    *,
    k: int = 60,
    top_n: int = 8,
) -> list[FusedPassage]:
    """Fuse two ranked chunk lists using Reciprocal Rank Fusion: sum(1 / (k + rank))."""
    if k <= 0:
        raise ValueError("RRF constant k must be positive")
    if top_n <= 0:
        return []

    scores: dict[UUID, float] = {}
    chunks: dict[UUID, RankedChunk] = {}
    vector_ranks: dict[UUID, int] = {}
    fts_ranks: dict[UUID, int] = {}

    for fallback_rank, chunk in enumerate(semantic_results, start=1):
        rank = chunk.rank if chunk.rank > 0 else fallback_rank
        chunks[chunk.chunk_id] = chunk
        vector_ranks[chunk.chunk_id] = rank
        scores[chunk.chunk_id] = scores.get(chunk.chunk_id, 0.0) + 1.0 / (k + rank)

    for fallback_rank, chunk in enumerate(fulltext_results, start=1):
        rank = chunk.rank if chunk.rank > 0 else fallback_rank
        chunks.setdefault(chunk.chunk_id, chunk)
        fts_ranks[chunk.chunk_id] = rank
        scores[chunk.chunk_id] = scores.get(chunk.chunk_id, 0.0) + 1.0 / (k + rank)

    def sort_key(chunk_id: UUID) -> tuple[float, int, str]:
        best_rank = min(
            vector_ranks.get(chunk_id, 10**9),
            fts_ranks.get(chunk_id, 10**9),
        )
        return (-scores[chunk_id], best_rank, str(chunk_id))

    ordered_ids = sorted(scores, key=sort_key)[:top_n]
    return [
        FusedPassage(
            chunk=chunks[chunk_id],
            rrf_score=scores[chunk_id],
            vector_rank=vector_ranks.get(chunk_id),
            fts_rank=fts_ranks.get(chunk_id),
        )
        for chunk_id in ordered_ids
    ]
