"""Load Docling-converted filings into source_documents."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from uuid import uuid4

from sqlalchemy.dialects.postgresql import insert

from app.config import settings
from app.database.models.source_documents import SourceDocument
from sqlalchemy import create_engine, func

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
MARKDOWN_DIR = DATA_DIR / "markdown"
COMPANIES = {
    "AAPL": "Apple Inc.",
    "MSFT": "Microsoft Corporation",
    "NVDA": "NVIDIA Corporation",
    "AMZN": "Amazon.com, Inc.",
    "GOOGL": "Alphabet Inc.",
}


def load_records() -> list[dict[str, object]]:
    manifest_path = MARKDOWN_DIR / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    filings = manifest["filings"]
    if not filings:
        raise ValueError(f"No filings found in {manifest_path}")

    records = []
    seen_urls: set[str] = set()
    for filing in filings:
        ticker = filing["ticker"]
        source_url = filing["source_url"]
        if ticker not in COMPANIES:
            raise ValueError(f"Unsupported ticker in manifest: {ticker}")
        if source_url in seen_urls:
            raise ValueError(f"Duplicate source URL in manifest: {source_url}")
        seen_urls.add(source_url)

        relative_path = Path(filing["local_path"])
        if relative_path.is_absolute() or ".." in relative_path.parts:
            raise ValueError(f"Invalid local_path in manifest: {relative_path}")
        markdown_path = MARKDOWN_DIR / relative_path
        content = markdown_path.read_text(encoding="utf-8")
        if not content.strip():
            raise ValueError(f"Markdown file is empty: {markdown_path}")

        filing_date = date.fromisoformat(filing["filing_date"])
        report_date = filing.get("report_date") or filing["filing_date"]
        records.append(
            {
                "id": uuid4(),
                "ticker": ticker,
                "company": COMPANIES[ticker],
                "filing_type": filing["form"],
                "filing_date": filing_date,
                "year": int(report_date[:4]),
                "accession_number": filing.get("accession_number"),
                "source_url": source_url,
                "normalized_markdown": content,
            }
        )
    return records


def import_markdown() -> int:
    records = load_records()
    statement = insert(SourceDocument).values(records)
    statement = statement.on_conflict_do_update(
        index_elements=[SourceDocument.source_url],
        set_={
            "ticker": statement.excluded.ticker,
            "company": statement.excluded.company,
            "filing_type": statement.excluded.filing_type,
            "filing_date": statement.excluded.filing_date,
            "year": statement.excluded.year,
            "accession_number": statement.excluded.accession_number,
            "normalized_markdown": statement.excluded.normalized_markdown,
            "updated_at": func.now(),
        },
    )

    engine = create_engine(settings.database_url, pool_pre_ping=True)
    try:
        with engine.begin() as connection:
            connection.execute(statement)
    finally:
        engine.dispose()
    return len(records)


if __name__ == "__main__":
    count = import_markdown()
    print(f"Upserted {count} filing(s) into source_documents")