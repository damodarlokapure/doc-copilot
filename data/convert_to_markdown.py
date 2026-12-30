"""Convert downloaded SEC filings to Markdown with Docling."""

from __future__ import annotations

import json
from pathlib import Path

from docling.document_converter import DocumentConverter

DATA_DIR = Path(__file__).resolve().parent
DOWNLOADS_DIR = DATA_DIR / "downloads"
MARKDOWN_DIR = DATA_DIR / "markdown"


def convert_filings() -> int:
    source_manifest_path = DOWNLOADS_DIR / "manifest.json"
    manifest = json.loads(source_manifest_path.read_text(encoding="utf-8"))
    filings = manifest["filings"]

    source_paths = {
        path.relative_to(DOWNLOADS_DIR).as_posix()
        for path in DOWNLOADS_DIR.rglob("*")
        if path.is_file() and path.suffix.lower() in {".htm", ".html"}
    }
    manifest_paths = {entry["local_path"].replace("\\", "/") for entry in filings}
    if source_paths != manifest_paths:
        missing_from_manifest = sorted(source_paths - manifest_paths)
        missing_files = sorted(manifest_paths - source_paths)
        raise ValueError(
            "The source manifest and HTML files differ. "
            f"Unlisted files: {missing_from_manifest}; missing files: {missing_files}"
        )

    converter = DocumentConverter()
    for entry in filings:
        relative_source = Path(entry["local_path"].replace("\\", "/"))
        source_path = DOWNLOADS_DIR / relative_source
        output_path = MARKDOWN_DIR / relative_source.with_suffix(".md")
        output_path.parent.mkdir(parents=True, exist_ok=True)

        result = converter.convert(source_path)
        output_path.write_text(result.document.export_to_markdown(), encoding="utf-8")
        entry["local_path"] = relative_source.with_suffix(".md").as_posix()
        print(f"Converted {relative_source.as_posix()} -> {entry['local_path']}")

    (MARKDOWN_DIR / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return len(filings)


if __name__ == "__main__":
    converted_count = convert_filings()
    print(f"Converted {converted_count} filing(s) to {MARKDOWN_DIR}")
