"""Create initial Document Copilot schema.

Revision ID: 20261229initial
Revises:
Create Date: 2026-12-29
"""

from alembic import op


revision = "20261229initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("create extension if not exists vector")

    op.execute(
        """
        create table users (
            id uuid primary key references auth.users(id) on delete cascade,
            display_name varchar(255),
            created_at timestamptz not null default now(),
            updated_at timestamptz not null default now()
        )
        """
    )

    op.execute(
        """
        create table source_documents (
            id uuid primary key,
            ticker varchar(16) not null,
            company varchar(255) not null,
            filing_type varchar(32) not null,
            filing_date date not null,
            year integer not null,
            accession_number varchar(64),
            source_url text not null,
            normalized_markdown text not null,
            created_at timestamptz not null default now(),
            updated_at timestamptz not null default now(),
            constraint uq_source_documents_source_url unique (source_url)
        )
        """
    )

    op.execute(
        """
        create table document_chunks (
            id uuid primary key,
            document_id uuid not null references source_documents(id) on delete cascade,
            chunk_index integer not null,
            chunk_text text not null,
            page varchar(64),
            section varchar(255),
            token_count integer,
            embedding vector(768),
            search_vector tsvector generated always as (
                to_tsvector('english', coalesce(chunk_text, ''))
            ) stored,
            metadata jsonb not null default '{}'::jsonb,
            created_at timestamptz not null default now(),
            updated_at timestamptz not null default now(),
            constraint uq_document_chunk_index unique (document_id, chunk_index)
        )
        """
    )

    op.execute("create index ix_document_chunks_document_id on document_chunks(document_id)")
    op.execute("create index ix_document_chunks_metadata on document_chunks using gin(metadata)")
    op.execute("create index ix_document_chunks_search_vector on document_chunks using gin(search_vector)")
    op.execute(
        "create index ix_document_chunks_embedding on document_chunks using hnsw (embedding vector_cosine_ops)"
    )

    op.execute(
        """
        create table chat_threads (
            id uuid primary key,
            owner_id uuid not null references users(id) on delete cascade,
            title varchar(255),
            created_at timestamptz not null default now(),
            updated_at timestamptz not null default now()
        )
        """
    )
    op.execute("create index ix_chat_threads_owner_id on chat_threads(owner_id)")

    op.execute(
        """
        create table chat_messages (
            id uuid primary key,
            thread_id uuid not null references chat_threads(id) on delete cascade,
            role varchar(16) not null,
            content text not null,
            message_parts jsonb,
            created_at timestamptz not null default now(),
            updated_at timestamptz not null default now(),
            constraint ck_chat_messages_role check (role in ('user', 'assistant'))
        )
        """
    )
    op.execute("create index ix_chat_messages_thread_id on chat_messages(thread_id)")

    op.execute(
        """
        create table message_citations (
            id uuid primary key,
            message_id uuid not null references chat_messages(id) on delete cascade,
            chunk_id uuid not null references document_chunks(id) on delete cascade,
            citation_index integer not null,
            excerpt text not null,
            created_at timestamptz not null default now(),
            updated_at timestamptz not null default now()
        )
        """
    )
    op.execute("create index ix_message_citations_message_id on message_citations(message_id)")
    op.execute("create index ix_message_citations_chunk_id on message_citations(chunk_id)")

    op.execute("alter table users enable row level security")
    op.execute("alter table chat_threads enable row level security")
    op.execute("alter table chat_messages enable row level security")
    op.execute("alter table message_citations enable row level security")
    op.execute("alter table source_documents enable row level security")
    op.execute("alter table document_chunks enable row level security")

    op.execute(
        """
        create policy users_select_own on users
        for select using (id = auth.uid())
        """
    )
    op.execute(
        """
        create policy chat_threads_owner_all on chat_threads
        for all using (owner_id = auth.uid())
        with check (owner_id = auth.uid())
        """
    )
    op.execute(
        """
        create policy chat_messages_owner_all on chat_messages
        for all using (
            exists (
                select 1 from chat_threads
                where chat_threads.id = chat_messages.thread_id
                  and chat_threads.owner_id = auth.uid()
            )
        )
        with check (
            exists (
                select 1 from chat_threads
                where chat_threads.id = chat_messages.thread_id
                  and chat_threads.owner_id = auth.uid()
            )
        )
        """
    )
    op.execute(
        """
        create policy message_citations_owner_all on message_citations
        for all using (
            exists (
                select 1
                from chat_messages
                join chat_threads on chat_threads.id = chat_messages.thread_id
                where chat_messages.id = message_citations.message_id
                  and chat_threads.owner_id = auth.uid()
            )
        )
        with check (
            exists (
                select 1
                from chat_messages
                join chat_threads on chat_threads.id = chat_messages.thread_id
                where chat_messages.id = message_citations.message_id
                  and chat_threads.owner_id = auth.uid()
            )
        )
        """
    )


def downgrade() -> None:
    op.execute("drop table if exists message_citations")
    op.execute("drop table if exists chat_messages")
    op.execute("drop table if exists chat_threads")
    op.execute("drop table if exists document_chunks")
    op.execute("drop table if exists source_documents")
    op.execute("drop table if exists users")
