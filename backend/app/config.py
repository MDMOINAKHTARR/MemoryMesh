"""Application settings loaded from environment variables and .env files."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from pydantic import BaseModel, Field

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent

LLMProviderName = Literal["gemini", "openai", "none"]

DEFAULT_MODELS: dict[str, str] = {
    "gemini": "gemini-2.0-flash",
    "openai": "gpt-4o-mini",
    "none": "none",
}


def _load_env_files() -> None:
    """Load .env from repository root and backend directory if present."""
    root_env = REPO_ROOT / ".env"
    backend_env = BACKEND_DIR / ".env"
    if root_env.exists():
        load_dotenv(root_env, override=False)
    if backend_env.exists():
        load_dotenv(backend_env, override=False)


def _resolve_path(raw: str, base_dir: Path) -> Path:
    path = Path(raw)
    return path if path.is_absolute() else (base_dir / path)


class Settings(BaseModel):
    """Typed runtime configuration for the MemoryMesh backend."""

    llm_provider: LLMProviderName = "none"
    llm_api_key: str = ""
    gemini_api_key: str = ""
    openai_api_key: str = ""
    llm_model: str = ""
    db_path: Path = Field(default_factory=lambda: BACKEND_DIR / "data" / "memorymesh.db")
    cache_dir: Path = Field(default_factory=lambda: BACKEND_DIR / ".llm_cache")
    embedding_model: str = "all-MiniLM-L6-v2"
    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ]
    )

    def resolved_api_key(self) -> str:
        """Return the API key for the active LLM provider."""
        if self.llm_provider == "gemini":
            return self.gemini_api_key or self.llm_api_key
        if self.llm_provider == "openai":
            return self.openai_api_key or self.llm_api_key
        return ""

    def resolved_model(self) -> str:
        """Return the active model name, falling back to provider defaults."""
        if self.llm_model:
            return self.llm_model
        return DEFAULT_MODELS[self.llm_provider]

    @classmethod
    def from_env(cls) -> Settings:
        """Construct Settings from environment variables and .env files."""
        _load_env_files()
        provider_raw = os.getenv("LLM_PROVIDER", "none").strip().lower()
        if provider_raw not in ("gemini", "openai", "none"):
            raise ValueError(
                f"Invalid LLM_PROVIDER '{provider_raw}'. Expected gemini, openai, or none."
            )
        provider: LLMProviderName = provider_raw  # type: ignore[assignment]
        cors_raw = os.getenv("CORS_ORIGINS", "")
        cors_origins = (
            [origin.strip() for origin in cors_raw.split(",") if origin.strip()]
            if cors_raw
            else ["http://localhost:5173", "http://127.0.0.1:5173"]
        )
        return cls(
            llm_provider=provider,
            llm_api_key=os.getenv("LLM_API_KEY", "").strip(),
            gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
            openai_api_key=os.getenv("OPENAI_API_KEY", "").strip(),
            llm_model=os.getenv("LLM_MODEL", "").strip(),
            db_path=_resolve_path(
                os.getenv("DB_PATH", "data/memorymesh.db").strip(), BACKEND_DIR
            ),
            cache_dir=_resolve_path(
                os.getenv("CACHE_DIR", ".llm_cache").strip(), BACKEND_DIR
            ),
            embedding_model=os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2").strip(),
            cors_origins=cors_origins,
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings.from_env()
