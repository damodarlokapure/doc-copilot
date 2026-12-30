"""End-to-end chat turn orchestration: agent run -> grounding validation."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from uuid import UUID

from pydantic_ai import Agent, ModelHTTPError

from app.assistant.agent import get_document_agent
from app.assistant.deps import DocumentAgentDeps
from app.assistant.outputs import GroundedAnswer
from app.config import settings
from app.grounding.validator import GroundingValidator
from app.retrieval.retriever import DocumentRetriever

_RETRYABLE_STATUS_CODES = {404, 429, 503}


async def run_chat_turn(
    *,
    retriever: DocumentRetriever,
    user_id: UUID,
    thread_id: UUID,
    user_query: str,
    agent: Agent[DocumentAgentDeps, GroundedAnswer] | None = None,
    validator: GroundingValidator | None = None,
    on_status: Callable[[str, str], Awaitable[None]] | None = None,
) -> GroundedAnswer:
    """Execute one grounded assistant turn with automatic Gemini model-pool fallback."""
    active_validator = validator or GroundingValidator()

    if agent is not None:
        deps = DocumentAgentDeps(
            user_id=str(user_id),
            thread_id=str(thread_id),
            retriever=retriever,
            on_status=on_status,
        )
        await deps.emit_status("generating", "Analyzing question and searching filings...")
        result = await agent.run(user_query, deps=deps)
        await deps.emit_status("validating", "Verifying citations against retrieved passages...")
        return active_validator.validate(result.output, deps.retrieved_chunks)

    last_error: ModelHTTPError | None = None
    for idx, model_name in enumerate(settings.gemini_chat_models):
        deps = DocumentAgentDeps(
            user_id=str(user_id),
            thread_id=str(thread_id),
            retriever=retriever,
            on_status=on_status,
        )
        if idx == 0:
            await deps.emit_status("generating", "Analyzing question and searching filings...")
        else:
            await deps.emit_status("generating", f"Retrying with {model_name}...")
        try:
            result = await get_document_agent(model_name).run(user_query, deps=deps)
            await deps.emit_status("validating", "Verifying citations against retrieved passages...")
            return active_validator.validate(result.output, deps.retrieved_chunks)
        except ModelHTTPError as exc:
            if exc.status_code in _RETRYABLE_STATUS_CODES:
                last_error = exc
                continue
            raise

    assert last_error is not None
    raise last_error
