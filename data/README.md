# Data

Local data artifacts for development live here.

- `downloads/` holds raw source files fetched from SEC EDGAR, grouped by year.
- `markdown/` holds Docling-converted filings with the same year folders and its own manifest.
- Downloaded payloads are gitignored because the corpus can get large.
- Fetch a sample corpus with `uv run data/download.py` 

Convert the downloaded HTML filings with Docling from the backend environment:

```powershell
uv run --project backend python data/convert_to_markdown.py
```

The conversion script checks that every `.htm`/`.html` file is listed in the download manifest before processing. It writes Markdown under `markdown/` and updates `markdown/manifest.json` so each `local_path` points to the converted file.

Load the converted filings into the Supabase `source_documents` table from the backend directory:

```powershell
uv run python -m ingest.import_markdown
```

The import validates the manifest and Markdown files before connecting, and upserts on `source_url`, so rerunning it refreshes existing filings without duplicating them.

## Chunk and embed filings

Run the chunker from `backend/`. It reads imported `source_documents`, restores SEC Part/Item headings and page numbers from the Markdown footers, then uses Docling's HybridChunker. Hybrid is the production chunker; `--compare-chunkers` reports a HierarchicalChunker baseline without embedding or writing.

Start with a local-only dry run for one filing:

```powershell
uv run --extra ingest python -m ingest.chunk_embed --ticker AAPL --year 2025 --compare-chunkers
```

After reviewing a dry-run chunk, embed and write exactly that one chunk. For the current AAPL 2025 sample, the revenue discussion is chunk 158:

```powershell
uv run --extra ingest python -m ingest.chunk_embed --ticker AAPL --year 2025 --chunk-index 158 --max-chunks 1 --apply
```

The smoke-test command loads `sentence-transformers/all-MiniLM-L6-v2` locally, writes only that chunk, reads it back, and checks its vector width and generated full-text search vector. The model emits normalized 384-dimensional vectors, avoiding Gemini embedding API quotas. Apply the Alembic migration for the 384-dimensional vector column before writing chunks.

For later bounded continuation of one filing, use `--start-chunk N --max-chunks M --apply`; reruns skip chunks whose text/model/config fingerprint and embedding are unchanged. The explicit `--all --apply` switches are required to process the full matching corpus. The first run downloads the model from Hugging Face; inference is local, uses CPU by default (or an available accelerator), and has no per-request embedding API quota. Local tokenizer counts remain estimates.
