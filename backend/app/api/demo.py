"""POST /demo/seed and POST /demo/reset endpoints using the standard ingest pipeline."""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Request
from pydantic import BaseModel, Field

from app.demo_world import load_demo_events
from app.engine.pipeline import ingest
from app.store.models import Decision, SourceType

router = APIRouter(prefix="/demo", tags=["demo"])


class DemoEventItem(BaseModel):
    """Single demo event exposed to the UI so preset buttons never hardcode demo text."""

    index: int
    source: str
    source_type: SourceType
    observed_at: str
    text: str


class DemoSeedResponse(BaseModel):
    """Summary returned after ingesting all events from backend/data/demo_world.json."""

    status: str
    events_processed: int
    decisions: list[Decision] = Field(default_factory=list)


class DemoResetResponse(BaseModel):
    """Summary returned after clearing runtime state and resetting seeded defaults."""

    status: str
    claims_count: int
    decisions_count: int
    sources_count: int


@router.get("/events", response_model=list[DemoEventItem])
def list_demo_events(request: Request) -> list[DemoEventItem]:
    """Return the ordered demo_world.json event list for dynamic UI preset buttons."""
    settings = request.app.state.settings
    events = load_demo_events(settings.demo_data_path)
    return [
        DemoEventItem(
            index=idx,
            source=ev["source"],
            source_type=SourceType(ev["source_type"]),
            observed_at=ev["observed_at"],
            text=ev["text"],
        )
        for idx, ev in enumerate(events, start=1)
    ]


@router.post("/seed", response_model=DemoSeedResponse)
def seed_demo_world(request: Request) -> DemoSeedResponse:
    """Load demo_world.json and run every event through the standard ingest() pipeline."""
    settings = request.app.state.settings
    store = request.state.store
    events = load_demo_events(settings.demo_data_path)
    all_decisions: list[Decision] = []

    for event in events:
        result = ingest(
            text=event["text"],
            source_id=event["source"],
            source_type=SourceType(event["source_type"]),
            observed_at=event["observed_at"],
            context=None,
            store=store,
            llm=request.app.state.llm,
            embeddings=request.app.state.embeddings,
            settings=settings,
            event_bus=request.state.event_bus,
            graph_manager=request.state.graph,
        )
        all_decisions.extend(result.decisions)

    return DemoSeedResponse(
        status="seeded",
        events_processed=len(events),
        decisions=all_decisions,
    )


@router.post("/reset", response_model=DemoResetResponse)
def reset_demo_world(request: Request, background_tasks: BackgroundTasks) -> DemoResetResponse:
    """Wipe runtime claims, decisions, queue, and sources, and rebuild the graph."""
    store = request.state.store
    store.reset_demo_state()
    request.state.graph.rebuild(store)
    if not request.state.is_sandbox:
        background_tasks.add_task(request.app.state.mem0_index.close)
    return DemoResetResponse(
        status="reset",
        claims_count=len(store.claims.list_all()),
        decisions_count=len(store.decisions.list_all()),
        sources_count=len(store.sources.list_all()),
    )
