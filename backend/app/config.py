import os
from pathlib import Path
from typing import Annotated, Any, List
from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


IS_VERCEL = bool(os.getenv("VERCEL") or os.getenv("VERCEL_ENV"))
BASE_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BASE_DIR.parent
STORAGE_DIR = Path("/tmp/meditrace_storage") if IS_VERCEL else (BASE_DIR / "storage")
UPLOAD_DIR = STORAGE_DIR / "uploads"
VECTOR_DIR = STORAGE_DIR / "vectors"

try:
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    VECTOR_DIR.mkdir(parents=True, exist_ok=True)
except OSError:
    STORAGE_DIR = Path("/tmp/meditrace_storage")
    UPLOAD_DIR = STORAGE_DIR / "uploads"
    VECTOR_DIR = STORAGE_DIR / "vectors"
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    VECTOR_DIR.mkdir(parents=True, exist_ok=True)

_DEV_SECRET_PLACEHOLDER = "meditrace-dev-secret-key-change-in-production"


class Settings(BaseSettings):
    APP_NAME: str = "MediTrace API"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: str = "development"  # development | production
    ENABLE_DEMO_SEED: bool = False

    DATABASE_URL: str = f"sqlite:///{(STORAGE_DIR / 'meditrace.db').as_posix()}"
    SECRET_KEY: str = _DEV_SECRET_PLACEHOLDER
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24
    MAX_UPLOAD_SIZE_MB: int = 20
    ALLOWED_EXTENSIONS: tuple[str, ...] = (
        ".pdf",
        ".png",
        ".jpg",
        ".jpeg",
        ".webp",
        ".txt",
        ".csv",
        ".json",
    )
    # Configurable LLM provider (anthropic | openai | gemini)
    LLM_PROVIDER: str = ""
    LLM_API_KEY: str = ""
    LLM_MODEL: str = ""

    # Vector embeddings & retrieval settings
    EMBEDDING_PROVIDER: str = "auto" if IS_VERCEL else "local"  # local | openai | gemini | auto
    EMBEDDING_MODEL: str = "all-MiniLM-L6-v2"
    VECTOR_DB_PATH: str = ""
    BLOB_READ_WRITE_TOKEN: str = ""
    SIGNED_URL_TTL_SECONDS: int = 300
    CORS_ORIGINS: Annotated[List[str], NoDecode] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
    ]

    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def normalize_database_url(cls, value: Any) -> str:
        raw = value if (isinstance(value, str) and value.strip()) else (
            os.getenv("POSTGRES_URL")
            or os.getenv("POSTGRES_PRISMA_URL")
            or os.getenv("NEON_DATABASE_URL")
            or ""
        )
        if not raw or (isinstance(raw, str) and not raw.strip()):
            return f"sqlite:///{(STORAGE_DIR / 'meditrace.db').as_posix()}"
        if isinstance(raw, str) and raw.startswith("postgres://"):
            return raw.replace("postgres://", "postgresql://", 1)
        return raw

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: Any) -> List[str]:
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return []
            if stripped.startswith("["):
                import json

                return json.loads(stripped)
            return [origin.strip() for origin in stripped.split(",") if origin.strip()]
        return value

    @model_validator(mode="after")
    def validate_production_secret(self):
        if IS_VERCEL:
            for env_host in (os.getenv("VERCEL_URL"), os.getenv("VERCEL_PROJECT_PRODUCTION_URL")):
                if env_host:
                    origin = f"https://{env_host.strip()}"
                    if origin not in self.CORS_ORIGINS:
                        self.CORS_ORIGINS.append(origin)
        if self.ENVIRONMENT.lower() == "production" and (
            not self.SECRET_KEY or self.SECRET_KEY == _DEV_SECRET_PLACEHOLDER or len(self.SECRET_KEY) < 24
        ):
            raise ValueError(
                "SECRET_KEY must be set to a secure random string (>= 24 chars) when ENVIRONMENT=production."
            )
        return self

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
