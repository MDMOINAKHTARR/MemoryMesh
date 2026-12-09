"""Isolated hosted ledgers, backed by expiring SQLite snapshots in Redis."""

from __future__ import annotations

import base64
import logging
import os
import re
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import httpx
from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from app.engine.graph import MemoryGraphManager
from app.store.db import Database
from app.store.repositories import Store

_SESSION = re.compile(r"[0-9a-f]{64}")
_WRITES = {"/ingest", "/demo/reset", "/demo/seed"}
_READS = {
    "/meta", "/graph", "/claims", "/claims/history", "/decisions",
    "/sources", "/review", "/query", "/memory/search",
}
_CLAIM_DETAIL = re.compile(r"/claims/[a-zA-Z0-9_-]+/(history|confidence-curve)")
_SNAPSHOT_LIMIT = 1024 * 1024
_TTL_SECONDS = 7 * 24 * 60 * 60
_SAVE = """
local current = redis.call('GET', KEYS[1])
if (current and string.sub(current, 1, 32) or '') ~= ARGV[1] then
    return 0
end
redis.call('SET', KEYS[1], ARGV[2], 'EX', ARGV[3])
return 1
"""
_logger = logging.getLogger(__name__)


def _copy_database(source: Path, destination: Path) -> None:
    with closing(sqlite3.connect(source)) as original, closing(sqlite3.connect(destination)) as target:
        original.backup(target)


def _open_workspace(base: Store, path: Path, snapshot: str | None) -> tuple[Store, MemoryGraphManager]:
    if snapshot is None:
        _copy_database(base.db.db_path, path)
    else:
        path.write_bytes(base64.b64decode(snapshot[32:], validate=True))
    store = Store(Database(path), engine_cfg=base.engine_cfg)
    store.initialize()
    graph = MemoryGraphManager()
    graph.rebuild(store)
    return store, graph


def _snapshot(path: Path) -> bytes | None:
    destination = path.with_name("snapshot.db")
    _copy_database(path, destination)
    return destination.read_bytes() if destination.stat().st_size <= _SNAPSHOT_LIMIT else None


def install_workspace_middleware(app: FastAPI) -> None:
    """Select an isolated store for guest requests and persist successful writes."""
    url = os.getenv("UPSTASH_REDIS_REST_URL")
    token = os.getenv("UPSTASH_REDIS_REST_TOKEN")
    if not (url and token):
        url = os.getenv("MEMORYMESH_SANDBOX_REDIS_URL")
        token = os.getenv("MEMORYMESH_SANDBOX_REDIS_TOKEN")
    hosted = os.getenv("MEMORYMESH_HOSTED_DEMO") == "1"

    @app.middleware("http")
    async def select_workspace(request: Request, call_next):
        request.state.store = request.app.state.store
        request.state.graph = request.app.state.graph
        request.state.event_bus = request.app.state.event_bus
        request.state.is_sandbox = False
        session = request.headers.get("x-memorymesh-sandbox", "")
        valid_session = _SESSION.fullmatch(session) is not None
        request.state.sandbox_available = bool(hosted and url and token and valid_session)
        path = request.url.path
        write = request.method == "POST" and path in _WRITES
        read = request.method == "GET" and (path in _READS or _CLAIM_DETAIL.fullmatch(path))

        if not hosted or not (read or write):
            return await call_next(request)
        if not request.state.sandbox_available:
            if write:
                return JSONResponse({"detail": "A configured browser sandbox is required."}, status_code=503)
            return await call_next(request)

        async with httpx.AsyncClient(timeout=8, headers={"Authorization": f"Bearer {token}"}) as redis:
            async def command(*args):
                response = await redis.post(url, json=args)
                response.raise_for_status()
                return response.json()["result"]

            key = f"memorymesh:sandbox:v1:{session}"
            try:
                previous = await command("GET", key)
                if previous is None and read:
                    return await call_next(request)

                with TemporaryDirectory(prefix="memorymesh-sandbox-") as directory:
                    database = Path(directory) / "workspace.db"
                    request.state.store, request.state.graph = await run_in_threadpool(
                        _open_workspace, request.state.store, database, previous
                    )
                    request.state.is_sandbox = True
                    request.state.event_bus = None
                    response = await call_next(request)
                    if not write or not 200 <= response.status_code < 300:
                        return response
                    snapshot = await run_in_threadpool(_snapshot, database)
                    if snapshot is None:
                        return JSONResponse({"detail": "This sandbox is full. Reset it before adding more claims."}, status_code=413)
                    saved = await command(
                        "EVAL", _SAVE, 1, key, previous[:32] if previous else "",
                        uuid4().hex + base64.b64encode(snapshot).decode("ascii"), _TTL_SECONDS,
                    )
                    if saved != 1:
                        return JSONResponse({"detail": "The sandbox changed in another request. Try again."}, status_code=409)
                    return response
            except (httpx.HTTPError, KeyError, ValueError, sqlite3.Error) as exc:
                _logger.warning("Hosted sandbox storage request failed: %s", type(exc).__name__)
                return JSONResponse({"detail": "Sandbox storage is temporarily unavailable."}, status_code=503)
