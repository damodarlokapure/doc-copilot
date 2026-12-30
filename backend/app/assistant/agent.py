"""PydanticAI agent definition and bounded SEC-filing retrieval tools."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from uuid import UUID

from pydantic_ai import Agent, RunContext
from pydantic_ai.models import Model
from pydantic_ai.models.google import GoogleModel
from pydantic_ai.providers.google import GoogleProvider

from app.assistant.deps import DocumentAgentDeps
from app.assistant.outputs import GroundedAnswer
from app.config import settings
from app.retrieval.schemas import RankedChunk, SearchFilters

_INSTRUCTIONS_PATH = Path(__file__).resolve().with_name("instructions.md")


def _load_instructions() -> str:
    return _INSTRUCTIONS_PATH.read_text(encoding="utf-8").strip()


def _serialize_chunk(chunk: RankedChunk) -> dict[str, object]:
    return {
        "chunk_id": str(chunk.chunk_id),
        "document_id": str(chunk.document_id),
        "chunk_index": chunk.chunk_index,
        "ticker": chunk.ticker,
        "company": chunk.company,
        "filing_type": chunk.filing_type,
        "filing_date": chunk.filing_date.isoformat(),
        "year": chunk.year,
        "page": chunk.page,
        "section": chunk.section,
        "source_url": chunk.source_url,
        "chunk_text": chunk.chunk_text,
    }


def build_document_agent(
    model: Model | str | None = None,
) -> Agent[DocumentAgentDeps, GroundedAnswer]:
    """Build the Document Copilot PydanticAI agent with bounded retrieval tools."""
    resolved_model: Model | str
    if model is not None:
        resolved_model = model
    else:
        provider = GoogleProvider(api_key=settings.gemini_api_key)
        resolved_model = GoogleModel(settings.gemini_chat_model, provider=provider)

    agent = Agent(
        resolved_model,
        deps_type=DocumentAgentDeps,
        output_type=GroundedAnswer,
        instructions=_load_instructions(),
    )

    @agent.tool
    async def search_filings(
        ctx: RunContext[DocumentAgentDeps],
        query: str,
        tickers: list[str] | None = None,
        years: list[int] | None = None,
        filing_types: list[str] | None = None,
        top_k: int = 8,
    ) -> list[dict[str, object]]:
        """Search SEC filings using hybrid semantic + full-text retrieval."""
        await ctx.deps.emit_status("retrieving", "Searching SEC filings (pgvector + full-text)...")
        filters = (
            SearchFilters(tickers=tickers, years=years, filing_types=filing_types)
            if any(v is not None for v in (tickers, years, filing_types))
            else None
        )
        passages = await ctx.deps.retriever.search(
            query,
            filters=filters,
            top_k=min(max(top_k, 1), 15),
            include_neighbors=False,
        )
        results: list[dict[str, object]] = []
        for passage in passages:
            ctx.deps.record_chunk(passage.chunk)
            results.append(_serialize_chunk(passage.chunk))
        return results

    @agent.tool
    async def read_chunk(
        ctx: RunContext[DocumentAgentDeps],
        chunk_id: UUID,
    ) -> dict[str, object] | None:
        """Read a single SEC filing chunk by its UUID."""
        await ctx.deps.emit_status("retrieving", "Reading source filing passage...")
        chunk = await ctx.deps.retriever.read_chunk(chunk_id)
        if chunk is None:
            return None
        ctx.deps.record_chunk(chunk)
        return _serialize_chunk(chunk)

    @agent.tool
    async def read_surrounding_chunks(
        ctx: RunContext[DocumentAgentDeps],
        document_id: UUID,
        chunk_index: int,
        window: int = 1,
    ) -> list[dict[str, object]]:
        """Read adjacent chunks around chunk_index in the same SEC filing."""
        await ctx.deps.emit_status("retrieving", "Reading surrounding filing context...")
        chunks = await ctx.deps.retriever.read_surrounding(
            document_id,
            chunk_index,
            window=min(max(window, 1), 3),
        )
        for chunk in chunks:
            ctx.deps.record_chunk(chunk)
        return [_serialize_chunk(chunk) for chunk in chunks]

    return agent


@lru_cache(maxsize=8)
def get_document_agent(model_name: str | None = None) -> Agent[DocumentAgentDeps, GroundedAnswer]:
    """Return a cached Document Copilot agent for the given Gemini model name."""
    if model_name is None:
        return build_document_agent()
    provider = GoogleProvider(api_key=settings.gemini_api_key)
    return build_document_agent(model=GoogleModel(model_name, provider=provider))
