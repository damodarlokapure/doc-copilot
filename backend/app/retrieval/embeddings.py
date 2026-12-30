"""Local query embedding matching the 384-dim all-MiniLM-L6-v2 corpus vectors."""

from __future__ import annotations

import asyncio
import threading
from typing import Any, Protocol

EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
EMBEDDING_DIMENSIONS = 384


class QueryEmbedder(Protocol):
    """Async interface for embedding search queries."""

    async def embed_query(self, text: str) -> list[float]: ...


class LocalMiniLMEmbedder:
    """Lazy-loading local SentenceTransformer embedder for search queries."""

    def __init__(self, model_name: str = EMBEDDING_MODEL) -> None:
        self.model_name = model_name
        self._model: Any | None = None
        self._lock = threading.Lock()

    def _get_model(self) -> Any:
        if self._model is None:
            with self._lock:
                if self._model is None:
                    from sentence_transformers import SentenceTransformer

                    self._model = SentenceTransformer(self.model_name)
        return self._model

    def _encode_sync(self, text: str) -> list[float]:
        model = self._get_model()
        vector = model.encode(
            text,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        values = [float(x) for x in vector.tolist()]
        if len(values) != EMBEDDING_DIMENSIONS:
            raise ValueError(
                f"Expected {EMBEDDING_DIMENSIONS}-dim query embedding, got {len(values)}"
            )
        return values

    async def embed_query(self, text: str) -> list[float]:
        return await asyncio.to_thread(self._encode_sync, text)
