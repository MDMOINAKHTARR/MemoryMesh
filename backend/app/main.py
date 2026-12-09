"""FastAPI application entrypoint for MemoryMesh."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.bench import router as bench_router
from app.api.claims import router as claims_router
from app.api.decisions import router as decisions_router
from app.api.demo import router as demo_router
from app.api.graph import router as graph_router
from app.api.health import router as health_router
from app.api.ingest import router as ingest_router
from app.api.playground import router as playground_router
from app.api.meta import router as meta_router
from app.api.query import router as query_router
from app.api.review import router as review_router
from app.api.sources import router as sources_router
from app.api.stream import router as stream_router
from app.config import Settings, get_settings
from app.engine.events import DecisionEventBus
from app.engine.graph import MemoryGraphManager
from app.llm.embeddings import EmbeddingService
from app.llm.providers import create_llm_provider
from app.sandbox import install_workspace_middleware
from app.store.db import Database
from app.store.models import utc_now_iso
from app.store.repositories import Store
from benchmarks.runners.mem0_runner import Mem0Index

# API application metadata constants.
_API_TITLE = "MemoryMesh API"
_API_VERSION = "0.1.0"


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build and configure the FastAPI application with initialized SQLite store."""
    cfg = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        db = Database(cfg.db_path)
        store = Store(db, engine_cfg=cfg.engine)
        store.initialize()
        graph = MemoryGraphManager()
        graph.rebuild(store)
        event_bus = DecisionEventBus(
            max_queue_size=cfg.engine.sse.subscriber_queue_size
        )

        app.state.settings = cfg
        app.state.store = store
        app.state.graph = graph
        app.state.event_bus = event_bus
        app.state.clock = utc_now_iso
        app.state.llm = create_llm_provider(cfg)
        app.state.embeddings = EmbeddingService(
            cfg.embedding_model or cfg.engine.embeddings.model
        )
        app.state.embeddings.warmup()
        app.state.mem0_index = Mem0Index(cfg)
        try:
            yield
        finally:
            app.state.mem0_index.close()

    app = FastAPI(
        title=_API_TITLE,
        version=_API_VERSION,
        description="Conflict-aware long-term memory layer for AI agents.",
        lifespan=lifespan,
    )
    install_workspace_middleware(app)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins or [],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(health_router)
    app.include_router(meta_router)
    app.include_router(ingest_router)
    app.include_router(decisions_router)
    app.include_router(claims_router)
    app.include_router(sources_router)
    app.include_router(query_router)
    app.include_router(review_router)
    app.include_router(graph_router)
    app.include_router(stream_router)
    app.include_router(demo_router)
    app.include_router(bench_router)
    app.include_router(playground_router)
    return app


app = create_app()
