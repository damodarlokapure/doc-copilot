# Document Copilot

An internal AI research assistant that lets analysts query a curated corpus of SEC 10-K filings in plain English and get grounded, citable answers with one-click source passage verification.

## Overview

Document Copilot is built for **Driftwood Capital**, an independent equity research firm whose analysts spend roughly half of every week doing source-document intake across SEC filings before they can produce original analysis. Instead of manually scanning hundreds of pages of 10-Ks for revenue mix tables, segment operating margins, or year-over-year risk-factor changes, analysts can ask questions in plain English and immediately verify every claim against the exact filing passage.

### Core Guarantees
- **Grounded in the corpus only**: Every answer is synthesized strictly from retrieved SEC filing passages; if the corpus lacks evidence, the assistant says so explicitly rather than guessing.
- **Fail-closed citation validation**: Every citation returned by the LLM is verified against the chunks actually retrieved during that turn before anything is streamed or persisted.
- **One-click verification**: Every claim links to a clickable citation chip (`[1] AAPL 2025 10-K · p.23`) that opens the exact retrieved excerpt and SEC EDGAR filing link.
- **Multi-user & persistent**: Authenticated with Supabase email auth, with per-user thread ownership, ChatGPT-style auto-titled conversations, thread deletion, and dark mode.

### Sample Corpus
The default corpus covers **25 SEC Form 10-K filings** (fiscal years **2021–2025**) across **5 companies**:
- **Apple (`AAPL`)** · **Amazon (`AMZN`)** · **Alphabet (`GOOGL`)** · **Microsoft (`MSFT`)** · **NVIDIA (`NVDA`)**

Full client brief: [docs/client-brief.md](docs/client-brief.md)

---

## Stack

| Layer | Choice |
| --- | --- |
| Backend | Python 3.12+ · FastAPI · Uvicorn · PydanticAI · `structlog` |
| Frontend | Vite · React · TypeScript · Tailwind CSS · Vercel AI SDK (`@ai-sdk/react`) |
| Database | Supabase Postgres (`users`, `chat_threads`, `chat_messages`, `message_citations`, `source_documents`, `document_chunks`) |
| Migrations | SQLAlchemy 2.0 + Alembic |
| Retrieval | `pgvector` (HNSW cosine) + Postgres `tsvector` (GIN) + Reciprocal Rank Fusion (RRF) |
| Embeddings | Local `sentence-transformers/all-MiniLM-L6-v2` (normalized 384-dim vectors) |
| Auth | Supabase Auth (email + JWT bearer verification) |
| LLM | Google Gemini (with automatic model-pool fallback) |
| Hosting | Railway (backend + frontend) + Supabase |

---

## End-to-End Pipeline & Workflow

```mermaid
flowchart LR
    subgraph Ingestion["1. Ingestion Pipeline (Offline / CLI)"]
        A[SEC EDGAR HTML<br/>data/download.py] --> B[Normalized Markdown<br/>ingest/import_markdown.py]
        B --> C[HybridChunker 256 tokens<br/>+ all-MiniLM-L6-v2 384-dim<br/>ingest/chunk_embed.py]
        C --> D[(Supabase Postgres<br/>source_documents + document_chunks<br/>HNSW + GIN tsvector)]
    end

    subgraph Live["2. Live Query & Grounding Pipeline"]
        U[Analyst Browser<br/>React SPA] -->|POST /chat/stream + JWT| API[FastAPI<br/>auth/dependencies.py]
        API --> ORCH[Chat Orchestrator<br/>chat/orchestrator.py]
        ORCH --> AGENT[PydanticAI Agent<br/>assistant/agent.py]
        AGENT -->|search_filings / read_chunk| RET[Hybrid Retriever<br/>pgvector + FTS + RRF]
        RET <--> D
        AGENT --> VAL[GroundingValidator<br/>grounding/validator.py]
        VAL -->|SSE: data-status, text-delta, data-citation| U
        VAL -->|Atomic persist| D
    end
```

### 1. Ingestion Pipeline
1. **Download**: `data/download.py` fetches SEC 10-K filings (AAPL, MSFT, NVDA, AMZN, GOOGL, 2021–2025) into `data/downloads/` with `manifest.json`.
2. **Markdown Normalization**: `backend/ingest/import_markdown.py` stores normalized filing Markdown and metadata in `source_documents`.
3. **Chunking & Embedding**: `backend/ingest/chunk_embed.py` restores SEC `PART`/`ITEM` headings, chunks pages with Docling's `HybridChunker` (`max_tokens=256`), computes normalized 384-dimensional `all-MiniLM-L6-v2` embeddings, and upserts `document_chunks` idempotently (Postgres auto-populates the generated `search_vector` `tsvector` column).

### 2. Hybrid Retrieval (`backend/app/retrieval/`)
1. **Query Embedding**: `LocalMiniLMEmbedder` encodes the user query into a normalized 384-dim vector off the event loop (`asyncio.to_thread`).
2. **Dual Search**: `semantic_search` (`pgvector` cosine distance `<=>`) and `fulltext_search` (`websearch_to_tsquery` + `ts_rank_cd`) run concurrently with pushed-down metadata filters (`tickers`, `years`, `filing_types`).
3. **Fusion & Context**: `reciprocal_rank_fusion` merges both ranked lists (`sum(1 / (k + rank))`, `k=60`), and `fetch_surrounding_chunks` provides adjacent passage context.

### 3. PydanticAI Agent & Grounding (`backend/app/assistant/`, `backend/app/grounding/`)
1. **Bounded Tools**: The PydanticAI agent receives `DocumentAgentDeps` and bounded tools (`search_filings`, `read_chunk`, `read_surrounding_chunks`) — no agent-generated SQL.
2. **Model Pool Fallback**: `run_chat_turn` automatically falls back across `settings.gemini_chat_models` on `404`/`429`/`503` responses.
3. **Fail-Closed Grounding**: `GroundingValidator` verifies every citation `chunk_id` exists in `deps.retrieved_chunks`, normalizes authoritative filing metadata, and rejects ungrounded answers.

### 4. Streaming & Trust UI (`backend/app/chat/`, `frontend/src/components/chat/`)
1. **Live Status Updates**: `POST /chat/stream` emits AI SDK v1 SSE `data-status` events (`generating` → `retrieving` → `validating` → `saving`) in real time while the analyst waits.
2. **Answer & Citations**: Streams `text-delta` and `data-citation` parts, then atomically persists `chat_messages` (ordered by `created_at, role DESC, id`) and `message_citations` in Postgres, auto-titling new threads from the first question.
3. **Trust UI**: Renders Markdown tables/lists, clickable citation chips, a slide-over **Source Passage Panel** with the exact filing excerpt + SEC EDGAR link, thread deletion, and dark mode.

---

## Repo Layout

```text
document-copilot/
├── AGENTS.md           # agent instructions
├── README.md           # this file
├── data/               # SEC EDGAR download script + local corpus (gitignored)
├── docs/               # architecture, client brief, setup guides, todos
├── backend/            # FastAPI service, ingestion, retrieval, PydanticAI agent
└── frontend/           # Vite + React + TypeScript SPA
```

---

## Prerequisites

- **Python 3.12+** and **[uv](https://docs.astral.sh/uv/getting-started/installation/)**
- **Node.js 20+** and **npm** / **pnpm**
- **Supabase project** ([docs/guides/supabase-setup.md](docs/guides/supabase-setup.md))
- **Gemini API key** ([Google AI Studio](https://aistudio.google.com/app/apikey))

---

## Running Locally

### 1. Backend (`http://127.0.0.1:8000`)

Create `backend/.env` from `backend/.env.example` and fill in `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `DATABASE_URL`, `GEMINI_API_KEY`, and `ALLOWED_ORIGINS=http://localhost:5173`.

```powershell
cd backend
uv sync
uv run alembic upgrade head
uv run --no-sync uvicorn app.main:app --reload
```

### 2. Frontend (`http://localhost:5173`)

Create `frontend/.env` with `VITE_API_BASE_URL=http://127.0.0.1:8000`, `VITE_SUPABASE_URL`, and `VITE_SUPABASE_ANON_KEY`.

```powershell
cd frontend
npm install
npm run dev
```

---

## Ingesting / Updating the Corpus

1. Download SEC 10-K filings (edit `USER_AGENT` in `data/download.py` first):
   ```powershell
   uv run data/download.py
   ```
2. Import normalized Markdown into `source_documents` and chunk/embed into `document_chunks`:
   ```powershell
   cd backend
   uv run --no-sync python -m ingest.import_markdown
   uv run --no-sync python -m ingest.chunk_embed
   ```
   Both scripts are idempotent and skip already-ingested documents/chunks.

---

## Running Tests & Linting

```powershell
# Backend unit tests (no network/DB required) + ruff
cd backend
uv run --no-sync pytest -m "not integration" -v
uv run --no-sync ruff check app tests

# Backend live retrieval integration test (requires Supabase)
uv run --no-sync pytest -m integration -v

# Frontend build + lint
cd frontend
npm run build
npm run lint
```
