"""Hybrid retrieval package for Document Copilot."""

from app.retrieval.embeddings import EMBEDDING_DIMENSIONS, EMBEDDING_MODEL, LocalMiniLMEmbedder, QueryEmbedder
from app.retrieval.fusion import reciprocal_rank_fusion
from app.retrieval.retriever import DocumentRetriever
from app.retrieval.schemas import FusedPassage, RankedChunk, SearchFilters

__all__ = [
    "DocumentRetriever",
    "EMBEDDING_DIMENSIONS",
    "EMBEDDING_MODEL",
    "FusedPassage",
    "LocalMiniLMEmbedder",
    "QueryEmbedder",
    "RankedChunk",
    "SearchFilters",
    "reciprocal_rank_fusion",
]
