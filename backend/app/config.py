from pathlib import Path
from typing import Annotated
from urllib.parse import quote

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

_ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


class Settings(BaseSettings):
    supabase_url: str
    supabase_anon_key: str
    supabase_service_role_key: str
    database_url: str

    gemini_api_key: str
    gemini_chat_model: str = "gemini-3.5-flash-lite"
    gemini_chat_models: list[str] = [
        "gemini-3.5-flash-lite",
        "gemini-3.8-flash",
        "gemini-4-hydrogen",
        "gemini-4-neon",
        "gemini-4-carbon",
        "gemini-helium",
    ]
    gemini_embedding_model: str = "gemini-embedding-001"
    gemini_embedding_dimensions: int = Field(default=768, gt=0)

    groq_api_key: str = ""
    groq_chat_model: str = "qwen/qwen3-32b"

    allowed_origins: Annotated[list[str], NoDecode]

    model_config = SettingsConfigDict(
        env_file=_ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        scheme, separator, remainder = value.partition("://")
        if not separator:
            return value

        if scheme == "postgres":
            scheme = "postgresql"

        credentials, at_separator, host_and_path = remainder.rpartition("@")
        if at_separator and ":" in credentials:
            username, password = credentials.split(":", 1)
            username = quote(username, safe="")
            password = quote(password, safe="%")
            remainder = f"{username}:{password}@{host_and_path}"

        return f"postgresql+psycopg://{remainder}" if scheme in {"postgresql", "postgres"} else value

    @field_validator("allowed_origins", mode="before")
    @classmethod
    def parse_allowed_origins(cls, value: str | list[str]) -> list[str]:
        origins = value.split(",") if isinstance(value, str) else value
        parsed = [origin.strip() for origin in origins if origin.strip()]
        if not parsed:
            raise ValueError("ALLOWED_ORIGINS must contain at least one origin")
        return parsed


settings = Settings()
