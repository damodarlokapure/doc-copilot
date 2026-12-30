"""Switch chunk embeddings to 384-dimensional all-MiniLM-L6-v2 vectors.

Revision ID: 20261229minilm
Revises: 20261229initial
Create Date: 2026-12-29
"""

from alembic import op


revision = "20261229minilm"
down_revision = "20261229initial"
branch_labels = None
depends_on = None


def _require_empty_chunks() -> None:
    op.execute(
        """
        do $$
        begin
            if exists (select 1 from document_chunks) then
                raise exception 'document_chunks must be empty before changing embedding dimensions';
            end if;
        end
        $$
        """
    )


def upgrade() -> None:
    _require_empty_chunks()
    op.execute("drop index ix_document_chunks_embedding")
    op.execute(
        "alter table document_chunks alter column embedding type vector(384) "
        "using embedding::vector(384)"
    )
    op.execute(
        "create index ix_document_chunks_embedding on document_chunks "
        "using hnsw (embedding vector_cosine_ops) with (m = 16, ef_construction = 64)"
    )


def downgrade() -> None:
    _require_empty_chunks()
    op.execute("drop index ix_document_chunks_embedding")
    op.execute(
        "alter table document_chunks alter column embedding type vector(768) "
        "using embedding::vector(768)"
    )
    op.execute(
        "create index ix_document_chunks_embedding on document_chunks "
        "using hnsw (embedding vector_cosine_ops) with (m = 16, ef_construction = 64)"
    )