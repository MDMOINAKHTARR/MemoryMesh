"""FastAPI application entrypoint for MemoryMesh."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.health import router as health_router
from app.config import Settings, get_settings
from app.llm.embeddings import EmbeddingService
from app.llm.providers import create_llm_provider
from app.store.db import Database
from app.store.repositories import Store


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build and configure the FastAPI application with initialized SQLite store."""
    cfg = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        db = Database(cfg.db_path)
        store = Store(db)
        store.initialize()
        app.state.settings = cfg
        app.state.store = store
        app.state.llm = create_llm_provider(cfg)
        app.state.embeddings = EmbeddingService(cfg.embedding_model)
        yield

    app = FastAPI(
        title="MemoryMesh API",
        version="0.1.0",
        description="Conflict-aware long-term memory layer for AI agents.",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(health_router)
    return app


app = create_app()
