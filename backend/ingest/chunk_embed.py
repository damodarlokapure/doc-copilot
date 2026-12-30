"""Chunk stored SEC filing Markdown, embed chunks, and write them to Postgres."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
from dataclasses import dataclass
from importlib.metadata import version
from typing import Any
from uuid import uuid4

from docling.chunking import HierarchicalChunker, HybridChunker
from docling.datamodel.base_models import InputFormat
from docling.document_converter import DocumentConverter
from docling_core.transforms.chunker.tokenizer.huggingface import HuggingFaceTokenizer
from sqlalchemy import create_engine, delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.config import settings
from app.database.models.document_chunks import DocumentChunk
from app.database.models.source_documents import SourceDocument

CHUNK_MAX_TOKENS = 256
EMBED_BATCH_SIZE = 16
EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
TOKENIZER_MODEL = EMBEDDING_MODEL
EMBEDDING_DIMENSIONS = 384
SEC_HEADING = re.compile(
    r"^\s*((?:PART\s+(?:I{1,3}|IV)\b.*)|(?:ITEM\s+\d+[A-Z]?\.\s+.{2,120}))\s*$",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ChunkRecord:
    index: int
    text: str
    page: str | None
    section: str | None
    token_count: int | None
    metadata: dict[str, Any]
    fingerprint: str


def _chunker() -> HybridChunker:
    tokenizer = HuggingFaceTokenizer.from_pretrained(
        TOKENIZER_MODEL,
        max_tokens=CHUNK_MAX_TOKENS,
    )
    return HybridChunker(tokenizer=tokenizer)


def _embedding_model() -> Any:
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(EMBEDDING_MODEL)


def add_sec_headings(markdown: str) -> str:
    """Restore section structure omitted by the HTML-to-Markdown export."""
    lines = []
    for line in markdown.splitlines():
        match = SEC_HEADING.fullmatch(line)
        lines.append(f"## {match.group(1).strip()}" if match else line)
    return "\n".join(lines)


def split_filing_pages(document: SourceDocument) -> list[tuple[int | None, str]]:
    footer = re.compile(
        rf"^\s*{re.escape(document.company)}\s*\|\s*{document.year}\s+Form\s+"
        rf"{re.escape(document.filing_type)}\s*\|\s*(\d+)\s*$",
        re.IGNORECASE,
    )
    pages = []
    lines = []
    active_headings: list[str] = []
    for line in document.normalized_markdown.splitlines():
        match = SEC_HEADING.fullmatch(line)
        if match:
            heading = match.group(1).strip()
            if heading.lower().startswith("part "):
                active_headings = [heading]
            else:
                active_headings = [*active_headings[:1], heading]

        page_match = footer.fullmatch(line)
        if page_match:
            body = "\n".join(lines).strip()
            if body:
                prefix = "\n".join(f"## {heading}" for heading in active_headings)
                pages.append((int(page_match.group(1)), add_sec_headings(f"{prefix}\n{body}")))
            lines = []
        else:
            lines.append(line)

    body = "\n".join(lines).strip()
    if body:
        prefix = "\n".join(f"## {heading}" for heading in active_headings)
        pages.append((None, add_sec_headings(f"{prefix}\n{body}")))
    return pages


def _page_numbers(chunk: Any) -> list[int]:
    return sorted(
        {
            provenance.page_no
            for item in chunk.meta.doc_items
            for provenance in item.prov
            if provenance.page_no is not None
        }
    )


def build_chunks(
    document: SourceDocument,
    chunker: HybridChunker,
    docling_document: Any,
    *,
    page_number: int | None = None,
    start_index: int = 0,
) -> list[ChunkRecord]:
    records = []
    for chunk in chunker.chunk(docling_document):
        text = chunker.contextualize(chunk).strip()
        if not text:
            continue

        headings = list(chunk.meta.headings or [])
        pages = _page_numbers(chunk) or ([page_number] if page_number is not None else [])
        doc_items = [item.self_ref for item in chunk.meta.doc_items]
        metadata: dict[str, Any] = {
            "ticker": document.ticker,
            "company": document.company,
            "filing_type": document.filing_type,
            "filing_date": document.filing_date.isoformat(),
            "year": document.year,
            "source_url": document.source_url,
            "headings": headings,
            "page_numbers": pages,
            "doc_items": doc_items,
            "raw_text": chunk.text,
            "chunker": "docling-hybrid",
            "docling_version": version("docling"),
            "tokenizer_model": TOKENIZER_MODEL,
            "token_count_source": TOKENIZER_MODEL,
            "chunk_max_tokens": CHUNK_MAX_TOKENS,
            "embedding_model": EMBEDDING_MODEL,
        }
        fingerprint_data = {
            "text": text,
            "model": EMBEDDING_MODEL,
            "dimensions": EMBEDDING_DIMENSIONS,
            "metadata": metadata,
        }
        fingerprint_input = json.dumps(fingerprint_data, sort_keys=True, ensure_ascii=False)
        fingerprint = hashlib.sha256(fingerprint_input.encode("utf-8")).hexdigest()
        metadata["ingest_fingerprint"] = fingerprint
        records.append(
            ChunkRecord(
                index=start_index + len(records),
                text=text,
                page=(str(pages[0]) if len(pages) == 1 else f"{pages[0]}-{pages[-1]}" if pages else None),
                section=" > ".join(headings)[:255] or None,
                token_count=chunker.tokenizer.count_tokens(text),
                metadata=metadata,
                fingerprint=fingerprint,
            )
        )
    return records


def embed_texts(texts: list[str], model: Any) -> list[list[float]]:
    embeddings = model.encode(
        texts,
        batch_size=EMBED_BATCH_SIZE,
        convert_to_numpy=True,
        normalize_embeddings=True,
        show_progress_bar=False,
    )
    if len(embeddings) != len(texts):
        raise ValueError(f"Expected {len(texts)} embeddings, received {len(embeddings)}")

    vectors = []
    for embedding in embeddings:
        if len(embedding) != EMBEDDING_DIMENSIONS:
            raise ValueError("BGE returned an embedding with an unexpected dimension")
        vector = [float(value) for value in embedding]
        if not all(math.isfinite(value) for value in vector):
            raise ValueError("BGE returned a non-finite embedding value")
        vectors.append(vector)
    return vectors


def _already_current(record: ChunkRecord, existing: DocumentChunk | None) -> bool:
    return (
        existing is not None
        and existing.embedding is not None
        and existing.metadata_.get("ingest_fingerprint") == record.fingerprint
    )


def _chunk_upsert(changed_rows: list[dict[str, Any]]) -> Any:
    statement = insert(DocumentChunk.__table__).values(changed_rows)
    return statement.on_conflict_do_update(
        constraint="uq_document_chunk_index",
        set_={
            "chunk_text": statement.excluded.chunk_text,
            "page": statement.excluded.page,
            "section": statement.excluded.section,
            "token_count": statement.excluded.token_count,
            "embedding": statement.excluded.embedding,
            "metadata": statement.excluded["metadata"],
            "updated_at": func.now(),
        },
    )


def ingest_document(
    engine: Engine,
    document: SourceDocument,
    chunks: list[ChunkRecord],
    model: Any | None,
    *,
    reconcile: bool,
) -> tuple[int, int]:
    with Session(engine) as session:
        existing = {
            row.chunk_index: row
            for row in session.scalars(
                select(DocumentChunk).where(DocumentChunk.document_id == document.id)
            )
        }

    pending = [record for record in chunks if not _already_current(record, existing.get(record.index))]
    if pending and model is None:
        return len(chunks), 0

    written = 0
    for offset in range(0, len(pending), EMBED_BATCH_SIZE):
        batch = pending[offset : offset + EMBED_BATCH_SIZE]
        vectors = embed_texts([record.text for record in batch], model)
        changed_rows = []
        for record, vector in zip(batch, vectors, strict=True):
            changed_rows.append(
                {
                    "id": existing[record.index].id if record.index in existing else uuid4(),
                    "document_id": document.id,
                    "chunk_index": record.index,
                    "chunk_text": record.text,
                    "page": record.page,
                    "section": record.section,
                    "token_count": record.token_count,
                    "embedding": vector,
                    "metadata": record.metadata,
                }
            )

        with engine.begin() as connection:
            connection.execute(_chunk_upsert(changed_rows))
        written += len(changed_rows)

    if reconcile:
        with engine.begin() as connection:
            keep_indexes = [record.index for record in chunks]
            stale = delete(DocumentChunk).where(DocumentChunk.document_id == document.id)
            if keep_indexes:
                stale = stale.where(DocumentChunk.chunk_index.not_in(keep_indexes))
            connection.execute(stale)

    return len(chunks), written


def verify_chunk(engine: Engine, document_id: Any, record: ChunkRecord) -> None:
    with Session(engine) as session:
        stored = session.scalar(
            select(DocumentChunk).where(
                DocumentChunk.document_id == document_id,
                DocumentChunk.chunk_index == record.index,
            )
        )
    if stored is None:
        raise RuntimeError("Written chunk could not be read back")
    if stored.chunk_text != record.text or stored.metadata_.get("ingest_fingerprint") != record.fingerprint:
        raise RuntimeError("Written chunk text or fingerprint did not match")
    if stored.embedding is None or len(stored.embedding) != EMBEDDING_DIMENSIONS:
        raise RuntimeError("Written chunk embedding has an unexpected dimension")
    if not stored.search_vector:
        raise RuntimeError("Generated full-text search vector is empty")


def _select_documents(engine: Engine, ticker: str | None, year: int | None) -> list[SourceDocument]:
    statement = select(SourceDocument).order_by(SourceDocument.ticker, SourceDocument.year, SourceDocument.filing_date)
    if ticker:
        statement = statement.where(SourceDocument.ticker == ticker.upper())
    if year:
        statement = statement.where(SourceDocument.year == year)
    with Session(engine) as session:
        return list(session.scalars(statement))


def _run(args: argparse.Namespace) -> int:
    if args.apply and not (args.all_documents or args.max_chunks):
        raise ValueError("Writing requires --max-chunks N or the explicit --all flag")
    if args.chunk_index is not None and args.max_chunks != 1:
        raise ValueError("A single --chunk-index run requires --max-chunks 1")
    if args.chunk_index is not None and not args.ticker:
        raise ValueError("--chunk-index requires --ticker to identify exactly one filing")
    if args.start_chunk and not args.ticker:
        raise ValueError("--start-chunk requires --ticker to identify one filing")
    if args.start_chunk and args.year is None:
        raise ValueError("--start-chunk requires --year to identify one filing")
    if args.chunk_index is not None and args.start_chunk:
        raise ValueError("Use either --chunk-index or --start-chunk, not both")
    if args.start_chunk and args.all_documents and args.max_chunks is None:
        raise ValueError("Resuming from --start-chunk requires a bounded --max-chunks value")

    engine = create_engine(settings.database_url, pool_pre_ping=True)
    model = _embedding_model() if args.apply else None
    try:
        documents = _select_documents(engine, args.ticker, args.year)
        converter = DocumentConverter()
        chunker = _chunker()
        if args.chunk_index is not None:
            if args.year is None:
                raise ValueError("--chunk-index requires --year to identify exactly one filing")
            if len(documents) != 1:
                raise ValueError(f"Expected one matching filing, found {len(documents)}")
        if args.start_chunk and len(documents) != 1:
            raise ValueError(f"Expected one matching filing, found {len(documents)}")

        total_chunks = 0
        total_embedded = 0
        max_chunks = args.max_chunks
        for document in documents:
            chunks = []
            page_documents = split_filing_pages(document)
            for page_number, page_markdown in page_documents:
                result = converter.convert_string(
                    page_markdown,
                    InputFormat.MD,
                    name=document.source_url.rsplit("/", 1)[-1],
                )
                if result.status.name != "SUCCESS":
                    raise ValueError(f"Docling failed to parse filing: {document.source_url}")
                chunks.extend(
                    build_chunks(
                        document,
                        chunker,
                        result.document,
                        page_number=page_number,
                        start_index=len(chunks),
                    )
                )
            if args.compare_chunkers:
                count = 0
                for _, page_markdown in page_documents:
                    page_doc = converter.convert_string(page_markdown, InputFormat.MD).document
                    count += sum(1 for _ in HierarchicalChunker().chunk(page_doc))
                print(f"{document.ticker} {document.year}: hierarchical baseline has {count} chunks")
            if args.chunk_index is not None:
                if args.chunk_index >= len(chunks):
                    raise ValueError(f"Chunk index {args.chunk_index} is out of range ({len(chunks)} chunks)")
                chunks = [chunks[args.chunk_index]]
            elif args.start_chunk:
                chunks = [record for record in chunks if record.index >= args.start_chunk]
            if max_chunks is not None:
                remaining = max_chunks - total_chunks
                chunks = chunks[:remaining]
            total_chunks += len(chunks)
            estimated_tokens = sum(record.token_count or 0 for record in chunks)
            if args.apply and chunks:
                _, embedded = ingest_document(
                    engine,
                    document,
                    chunks,
                    model,
                    reconcile=args.all_documents and max_chunks is None,
                )
                total_embedded += embedded
                if args.chunk_index is not None:
                    verify_chunk(engine, document.id, chunks[0])
                    print(
                        f"Verified chunk {chunks[0].index}: "
                        f"{EMBEDDING_DIMENSIONS}-dimensional MiniLM embedding, "
                        "matching text/fingerprint, generated search vector"
                    )
            print(
                f"{document.ticker} {document.year} {document.filing_type}: "
                f"{len(chunks)} chunk(s) selected, ~{estimated_tokens} tokenizer-estimated token(s)"
                + (f", {embedded} embedding(s) written" if args.apply and chunks else " (dry run)")
            )
            if max_chunks is not None and total_chunks >= max_chunks:
                break

        print(f"Selected {total_chunks} chunk(s); created {total_embedded} embedding(s)")
        return 0
    finally:
        engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ticker", help="Limit to one company ticker")
    parser.add_argument("--year", type=int, help="Limit to report year")
    parser.add_argument("--chunk-index", type=int, help="Select one zero-based chunk for a single filing")
    parser.add_argument("--start-chunk", type=int, default=0, help="Start at this zero-based chunk index for one filing")
    parser.add_argument("--max-chunks", type=int, help="Hard cap on chunks selected/written")
    parser.add_argument("--all", dest="all_documents", action="store_true", help="Explicitly allow processing the full matching corpus")
    parser.add_argument("--compare-chunkers", action="store_true", help="Compare hierarchical count during a dry run")
    parser.add_argument("--apply", action="store_true", help="Embed locally with all-MiniLM-L6-v2 and write chunks; otherwise only report the dry run")
    args = parser.parse_args()
    if args.compare_chunkers and args.apply:
        parser.error("--compare-chunkers is available only in dry-run mode")
    if args.max_chunks is not None and args.max_chunks < 1:
        parser.error("--max-chunks must be positive")
    if args.chunk_index is not None and args.chunk_index < 0:
        parser.error("--chunk-index cannot be negative")
    if args.start_chunk < 0:
        parser.error("--start-chunk cannot be negative")
    raise SystemExit(_run(args))


if __name__ == "__main__":
    main()
