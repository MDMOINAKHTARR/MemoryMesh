#!/usr/bin/env bash
set -euo pipefail

BASE_URL="${1:-http://127.0.0.1:8000}"

echo "=== MemoryMesh Smoke Test ($BASE_URL) ==="
curl -sf "$BASE_URL/health" >/dev/null
curl -sf -X POST "$BASE_URL/demo/reset" >/dev/null

python - "$BASE_URL" <<'PY'
import json
import sys
import urllib.request

base = sys.argv[1].rstrip("/")
with open("backend/data/demo_world.json", "r", encoding="utf-8") as f:
    events = json.load(f)

expected = ["INSERT", "INSERT", "INSERT", "INSERT", "COEXIST", "REPLACE", "QUARANTINE"]
actual = []

for idx, ev in enumerate(events, 1):
    payload = json.dumps({
        "text": ev["text"],
        "source_id": ev["source"],
        "source_type": ev["source_type"],
        "observed_at": ev["observed_at"],
    }).encode("utf-8")
    req = urllib.request.Request(
        f"{base}/ingest",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    act = data["decisions"][0]["action"]
    actual.append(act)
    print(f"  {idx}. {act:10s} | {ev['text']}")

assert actual == expected, f"Expected {expected}, got {actual}"

with urllib.request.urlopen(f"{base}/decisions", timeout=10) as resp:
    all_decisions = json.loads(resp.read().decode("utf-8"))
recheck = [d for d in all_decisions if d["action"] == "RECHECK"]
assert recheck, f"Expected at least one RECHECK decision in /decisions, got {[d['action'] for d in all_decisions]}"

with urllib.request.urlopen(f"{base}/graph", timeout=10) as resp:
    graph = json.loads(resp.read().decode("utf-8"))

py310 = [n for n in graph["nodes"] if n["object"] == "3.10"]
assert py310 and py310[0]["status"] == "HISTORICAL" and py310[0]["valid_to"], "3.10 must be HISTORICAL with valid_to"
print("SMOKE TEST PASSED")
PY
