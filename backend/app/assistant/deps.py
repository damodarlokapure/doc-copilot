"""Runtime dependencies injected into the Document Copilot PydanticAI agent."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from uuid import UUID

from app.retrieval.retriever import DocumentRetriever
from app.retrieval.schemas import RankedChunk


@dataclass
class DocumentAgentDeps:
    """Request-scoped dependencies and retrieved-chunk tracking for one turn."""

    user_id: str
    thread_id: str
    retriever: DocumentRetriever
    retrieved_chunks: dict[UUID, RankedChunk] = field(default_factory=dict)
    on_status: Callable[[str, str], Awaitable[None]] | None = None

    def record_chunk(self, chunk: RankedChunk) -> None:
        self.retrieved_chunks[chunk.chunk_id] = chunk

    async def emit_status(self, stage: str, label: str) -> None:
        if self.on_status is not None:
            await self.on_status(stage, label)
