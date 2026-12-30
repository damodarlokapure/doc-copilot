from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

from app.auth.routes import router as auth_router
from app.chat.routes import router as chat_router
from app.config import settings
from app.database.session import engine
from app.logging import configure_logging
from app.retrieval.embeddings import LocalMiniLMEmbedder


@asynccontextmanager
async def lifespan(app_instance: FastAPI):
    configure_logging()
    app_instance.state.embedder = LocalMiniLMEmbedder()
    yield
    await engine.dispose()


app = FastAPI(title="Document Copilot API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(auth_router)
app.include_router(chat_router)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


if __name__ == "__main__":
    uvicorn.run("app.main:app", host="127.0.0.1", port=8000)