# Backup Demo Video Recording Checklist

## Pre-Flight Checks
- [ ] Backend running on `http://127.0.0.1:8000` (`GET /health` returns `ok`).
- [ ] Workspace running on `http://localhost:5173/workspace` (`SSE: LIVE` in top-right).
- [ ] Set `OFFLINE_MODE=true` (or warm cache) if recording without reliable Wi-Fi.
- [ ] Browser zoom at `100%`, window at `1920x1080` (or `1366x768` laptop).
- [ ] Close unrelated tabs and desktop notifications.

## Recording Order (Under 3 Minutes)
1. **0:00 - 0:20:** Start on empty **Live Graph** (click **Reset** first). Introduce MemoryMesh one-liner.
2. **0:20 - 0:50:** Click preset **#1** (`3.10`), then preset **#3** (`legacy-sdk`), then preset **#6** (`3.12`). Highlight `REPLACE`, `HISTORICAL` lane, and `NEEDS RECHECK` badge.
3. **0:50 - 1:10:** Scrub **Time Travel** slider to March -> ask `"what Python does Server A use"` (`3.10`) -> click **Back to now** (`3.12`).
4. **1:10 - 1:30:** Click presets **#4** and **#5** (`Staging` vs `Prod` Postgres) -> highlight `COEXIST` and scope tags.
5. **1:30 - 2:00:** Click preset **#7** (`2.7` poison) -> open **Review Queue** -> click **Keep Old** -> show trust drop toast and **Sources & Trust** chart.
6. **2:00 - 2:30:** Open **Benchmark** / **Playground** and show ConflictBench-mini numbers.
7. **2:30 - 2:50:** Show 5-line Python SDK / MCP tool list in README.
