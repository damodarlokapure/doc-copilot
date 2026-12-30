# Backend

## Setup

```powershell
cd backend
uv sync
Copy-Item .env.example .env
```

Fill in the required values in `.env`, then start FastAPI:

```powershell
uv run uvicorn app.main:app --reload
```

Open:

- API docs: http://127.0.0.1:8000/docs
- Health check: http://127.0.0.1:8000/health

Stop the server with `Ctrl+C`.
