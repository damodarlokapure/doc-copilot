"""PydanticAI assistant package for Document Copilot."""

from app.assistant.agent import build_document_agent, get_document_agent
from app.assistant.deps import DocumentAgentDeps
from app.assistant.outputs import Citation, GroundedAnswer, SourcePassage

__all__ = [
    "Citation",
    "DocumentAgentDeps",
    "GroundedAnswer",
    "SourcePassage",
    "build_document_agent",
    "get_document_agent",
]
