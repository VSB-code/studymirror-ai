from functools import lru_cache
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Resolve the backend .env from this file so configuration works whether
    # Uvicorn is launched from the repo root, backend/, or a process manager.
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env",
        extra="ignore",
    )

    APP_NAME: str = "StudyMirror AI"
    DATABASE_URL: str = "postgresql+asyncpg://postgres:password@localhost:5432/studymirror"
    GEMINI_API_KEY: str = ""
    GEMINI_API_VERSION: str = "v1beta"

    # Optional generation providers. Embeddings stay on Gemini to preserve the
    # existing pgvector embedding space.
    OPENAI_API_KEY: str = ""
    ANTHROPIC_API_KEY: str = ""
    MISTRAL_API_KEY: str = ""
    GROQ_API_KEY: str = ""
    OPENROUTER_API_KEY: str = ""
    AI_PRIMARY_PROVIDER: str = "gemini"
    AI_FALLBACK_PROVIDERS: str = "openai,anthropic,mistral,groq,openrouter"
    AI_PROVIDER_TIMEOUT_SECONDS: float = Field(default=60, gt=0)
    AI_ORCHESTRATION_TIMEOUT_SECONDS: float = Field(default=85, gt=0)

    WEAKNESS_ACCURACY_THRESHOLD: float = Field(default=60.0, ge=0.0, le=100.0)
    WEAKNESS_MIN_ATTEMPTS: int = Field(default=2, ge=1, le=100)

    GEMINI_CHAT_MODEL: str = "gemini-3.8-flash"
    GEMINI_FAST_MODEL: str = "gemini-3.5-flash-lite"
    GEMINI_EMBED_MODEL: str = "gemini-embedding-2"
    EMBEDDING_PROFILE_VERSION: str = "v1"
    OPENAI_CHAT_MODEL: str = "gpt-6-luna"
    ANTHROPIC_CHAT_MODEL: str = "claude-sonnet-5"
    MISTRAL_CHAT_MODEL: str = "mistral-small-latest"
    GROQ_CHAT_MODEL: str = "openai/gpt-oss-120b"
    OPENROUTER_CHAT_MODEL: str = "meta-llama/llama-3.3-70b-instruct:free"
    # Embedding calls must request this output dimensionality to match chunks.embedding.
    EMBEDDING_DIM: int = 768
    EMBED_BATCH_SIZE: int = Field(default=16, ge=1, le=100)
    EMBED_CONCURRENCY: int = Field(default=2, ge=1, le=8)
    EMBED_BATCH_TIMEOUT_SECONDS: float = Field(default=60, gt=0)
    EMBED_SINGLE_TIMEOUT_SECONDS: float = Field(default=30, gt=0)
    EMBED_QUERY_TIMEOUT_SECONDS: float = Field(default=15, gt=0)
    EMBED_MAX_ATTEMPTS: int = Field(default=2, ge=1, le=4)

    LLM_TIMEOUT_SECONDS: float = Field(default=60, gt=0)
    LLM_MAX_ATTEMPTS: int = Field(default=2, ge=1, le=4)
    RAG_REQUEST_TIMEOUT_SECONDS: float = Field(default=85, gt=0)
    CHAT_RETRIEVAL_TIMEOUT_SECONDS: float = Field(default=20, gt=0)
    CHAT_STREAM_TIMEOUT_SECONDS: float = Field(default=60, gt=0)
    CHAT_FIRST_TOKEN_TIMEOUT_SECONDS: float = Field(default=18, gt=0)
    CHAT_MODEL_TIMEOUT_SECONDS: float = Field(default=35, gt=0)

    JWT_SECRET: str = "dev-secret-change-in-production"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 60 * 24 * 7

    CORS_ORIGINS: str = (
        "http://localhost:3000,http://localhost:3001,"
        "http://127.0.0.1:3000,http://127.0.0.1:3001"
    )

    @property
    def async_database_url(self) -> str:
        url = self.DATABASE_URL
        if url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql+asyncpg://", 1)
        elif url.startswith("postgresql://") and "+asyncpg" not in url:
            url = url.replace("postgresql://", "postgresql+asyncpg://", 1)

        parsed = urlparse(url)
        query = dict(parse_qsl(parsed.query))
        sslmode = query.pop("sslmode", None)
        if sslmode in ("require", "verify-ca", "verify-full"):
            query["ssl"] = "require"
        query.pop("channel_binding", None)
        return urlunparse(parsed._replace(query=urlencode(query)))

    @property
    def embedding_profile(self) -> str:
        """Identity for the model, vector size, and input formatting generation."""
        return f"{self.GEMINI_EMBED_MODEL}:{self.EMBEDDING_DIM}:{self.EMBEDDING_PROFILE_VERSION}"

    @property
    def cors_origin_list(self) -> list[str]:
        return [
            origin.strip().rstrip("/")
            for origin in self.CORS_ORIGINS.split(",")
            if origin.strip().rstrip("/")
        ]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
