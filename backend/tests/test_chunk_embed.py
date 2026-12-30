from datetime import date
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import UUID

import pytest
from sqlalchemy.dialects import postgresql

from app.database.models.source_documents import SourceDocument
from ingest import chunk_embed

DOCUMENT = SourceDocument(
    id=UUID("11111111-1111-1111-1111-111111111111"),
    ticker="AAPL",
    company="Apple Inc.",
    filing_type="10-K",
    filing_date=date(2025, 10, 31),
    year=2025,
    source_url="https://www.sec.gov/example.htm",
    normalized_markdown="Item 1. Business\nBody text.",
)


def test_add_sec_headings_restores_item_and_part_structure():
    markdown = "PART I\nItem 1. Business\nBody text.\n| Revenue | 100 |"

    normalized = chunk_embed.add_sec_headings(markdown)

    assert normalized.startswith("## PART I\n## Item 1. Business")
    assert "Body text." in normalized
    assert "| Revenue | 100 |" in normalized


def test_split_filing_pages_recovers_pages_and_section_context():
    document = SourceDocument(
        id=DOCUMENT.id,
        ticker=DOCUMENT.ticker,
        company=DOCUMENT.company,
        filing_type=DOCUMENT.filing_type,
        filing_date=DOCUMENT.filing_date,
        year=DOCUMENT.year,
        source_url=DOCUMENT.source_url,
        normalized_markdown=(
            "PART I\nItem 1. Business\nPage one passage.\n"
            "Apple Inc. | 2025 Form 10-K | 1\n"
            "Page two passage.\nApple Inc. | 2025 Form 10-K | 2"
        ),
    )

    pages = chunk_embed.split_filing_pages(document)

    assert [page for page, _ in pages] == [1, 2]
    assert "## PART I" in pages[0][1]
    assert "## Item 1. Business" in pages[0][1]
    assert "## PART I" in pages[1][1]
    assert "Page two passage." in pages[1][1]


def test_build_chunks_carries_filing_and_docling_metadata(monkeypatch):
    item = SimpleNamespace(
        self_ref="#/texts/4",
        prov=[SimpleNamespace(page_no=12)],
    )
    chunk = SimpleNamespace(
        text="Raw table passage",
        meta=SimpleNamespace(
            headings=["Item 7. Results"],
            captions=["Revenue by product"],
            doc_items=[item],
        ),
    )
    chunker = SimpleNamespace(
        chunk=lambda _doc: iter([chunk]),
        contextualize=lambda _chunk: "Item 7. Results\nRevenue was $100.",
        tokenizer=SimpleNamespace(count_tokens=lambda text: len(text.split())),
    )
    monkeypatch.setattr(chunk_embed, "version", lambda _package: "2.96.0")

    records = chunk_embed.build_chunks(DOCUMENT, chunker, object())

    assert len(records) == 1
    record = records[0]
    assert record.index == 0
    assert record.page == "12"
    assert record.section == "Item 7. Results"
    assert record.token_count == 6
    assert record.metadata["ticker"] == "AAPL"
    assert record.metadata["headings"] == ["Item 7. Results"]
    assert record.metadata["page_numbers"] == [12]
    assert record.metadata["doc_items"] == ["#/texts/4"]
    assert record.metadata["raw_text"] == "Raw table passage"
    assert len(record.fingerprint) == 64


def test_embed_texts_uses_normalized_local_bge_embeddings(monkeypatch):
    monkeypatch.setattr(chunk_embed, "EMBEDDING_DIMENSIONS", 3)
    model = SimpleNamespace(encode=Mock(return_value=[[0.1, 0.2, 0.3]]))

    values = chunk_embed.embed_texts(["one passage"], model)

    assert values == [[0.1, 0.2, 0.3]]
    model.encode.assert_called_once_with(
        ["one passage"],
        batch_size=chunk_embed.EMBED_BATCH_SIZE,
        convert_to_numpy=True,
        normalize_embeddings=True,
        show_progress_bar=False,
    )


def test_embed_texts_rejects_bad_vector_dimension(monkeypatch):
    monkeypatch.setattr(chunk_embed, "EMBEDDING_DIMENSIONS", 3)
    model = SimpleNamespace(encode=Mock(return_value=[[0.1, 0.2]]))

    with pytest.raises(ValueError, match="unexpected dimension"):
        chunk_embed.embed_texts(["one passage"], model)


def test_embed_texts_rejects_non_finite_vector_values(monkeypatch):
    monkeypatch.setattr(chunk_embed, "EMBEDDING_DIMENSIONS", 2)
    model = SimpleNamespace(encode=Mock(return_value=[[0.1, float("nan")]]))

    with pytest.raises(ValueError, match="non-finite"):
        chunk_embed.embed_texts(["one passage"], model)


def test_unchanged_chunk_is_skipped_only_when_embedding_exists():
    record = SimpleNamespace(fingerprint="fingerprint")
    existing = SimpleNamespace(
        embedding=[0.1],
        metadata_={"ingest_fingerprint": "fingerprint"},
    )

    assert chunk_embed._already_current(record, existing)
    existing.embedding = None
    assert not chunk_embed._already_current(record, existing)


def test_chunk_upsert_compiles_with_metadata_jsonb_column():
    statement = chunk_embed._chunk_upsert(
        [
            {
                "id": DOCUMENT.id,
                "document_id": DOCUMENT.id,
                "chunk_index": 0,
                "chunk_text": "A passage",
                "page": "1",
                "section": "Item 1",
                "token_count": 2,
                "embedding": [0.0] * chunk_embed.EMBEDDING_DIMENSIONS,
                "metadata": {"ticker": "AAPL"},
            }
        ]
    )

    sql = str(statement.compile(dialect=postgresql.dialect()))
    assert "ON CONFLICT ON CONSTRAINT uq_document_chunk_index DO UPDATE" in sql
    assert "metadata" in sql
