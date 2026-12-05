"""Isolated subprocess worker running mem0 OSS inside benchmarks/.venv-mem0.

Communicates over newline-delimited JSON on stdin/stdout so the core MemoryMesh
backend virtualenv never imports mem0ai or its transitive dependencies.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path
from typing import Any


def _extract_results(raw: Any) -> list[dict[str, Any]]:
    if isinstance(raw, dict):
        items = raw.get("results", [])
        return items if isinstance(items, list) else []
    if isinstance(raw, list):
        return raw
    return []


def _build_mem0_config(
    *,
    qdrant_path: str,
    llm_provider: str,
    llm_model: str,
    api_key: str,
    embedding_model: str,
) -> dict[str, Any]:
    hf_model = (
        embedding_model
        if "/" in embedding_model
        else f"sentence-transformers/{embedding_model}"
    )
    if llm_provider == "openai":
        llm_cfg = {
            "provider": "openai",
            "config": {
                "model": llm_model or "gpt-4o-mini",
                "api_key": api_key,
                "temperature": 0.0,
            },
        }
    elif llm_provider == "gemini":
        llm_cfg = {
            "provider": "gemini",
            "config": {
                "model": llm_model or "gemini-2.0-flash",
                "api_key": api_key,
                "temperature": 0.0,
            },
        }
    else:
        raise ValueError(
            f"mem0 OSS default configuration requires LLM_PROVIDER=openai or gemini (got '{llm_provider}')."
        )

    return {
        "llm": llm_cfg,
        "embedder": {
            "provider": "huggingface",
            "config": {
                "model": hf_model,
                "embedding_dims": 384,
            },
        },
        "vector_store": {
            "provider": "qdrant",
            "config": {
                "collection_name": "conflictbench_mini",
                "path": qdrant_path,
                "embedding_model_dims": 384,
            },
        },
    }


def main() -> None:
    tmp_root = Path(tempfile.mkdtemp(prefix="mem0_bench_"))
    os.environ.setdefault("MEM0_DIR", str(tmp_root / "mem0_home"))
    os.environ["MEM0_TELEMETRY"] = "false"

    llm_provider = os.environ.get("BENCH_LLM_PROVIDER", "none").strip().lower()
    llm_model = os.environ.get("BENCH_LLM_MODEL", "").strip()
    api_key = os.environ.get("BENCH_LLM_API_KEY", "").strip()
    embedding_model = os.environ.get("BENCH_EMBEDDING_MODEL", "all-MiniLM-L6-v2").strip()
    top_k = int(os.environ.get("BENCH_TOP_K", "5"))

    if llm_provider not in ("openai", "gemini") or not api_key:
        msg = (
            "mem0 OSS default configuration (infer=True) requires an active LLM provider "
            "(LLM_PROVIDER=openai or gemini) with a valid API key. "
            f"Current configuration: llm_provider='{llm_provider}', api_key_present={bool(api_key)}."
        )
        print(json.dumps({"ok": False, "error": msg}), flush=True)
        shutil.rmtree(tmp_root, ignore_errors=True)
        sys.exit(2)

    try:
        from mem0 import Memory

        qdrant_path = str(tmp_root / "qdrant")
        cfg = _build_mem0_config(
            qdrant_path=qdrant_path,
            llm_provider=llm_provider,
            llm_model=llm_model,
            api_key=api_key,
            embedding_model=embedding_model,
        )
        memory = Memory.from_config(cfg)

        # Wrap memory.llm.generate_response to count actual LLM invocations per ingest/answer.
        llm_counter = {"calls": 0}
        orig_generate = memory.llm.generate_response

        def _counted_generate(*args: Any, **kwargs: Any) -> Any:
            llm_counter["calls"] += 1
            return orig_generate(*args, **kwargs)

        memory.llm.generate_response = _counted_generate  # type: ignore[method-assign]
        user_id = "conflictbench_user"

        print(
            json.dumps(
                {
                    "ok": True,
                    "ready": True,
                    "llm_provider": llm_provider,
                    "llm_model": llm_model,
                    "embedding_model": embedding_model,
                }
            ),
            flush=True,
        )

        for raw_line in sys.stdin:
            line = raw_line.strip()
            if not line:
                continue
            req = json.loads(line)
            op = req.get("op")

            if op == "close":
                print(json.dumps({"ok": True}), flush=True)
                break

            if op == "reset":
                memory.reset()
                print(json.dumps({"ok": True}), flush=True)
                continue

            if op == "ingest":
                ev = req["event"]
                calls_before = llm_counter["calls"]
                t0 = time.perf_counter()
                res = memory.add(
                    str(ev["text"]),
                    user_id=user_id,
                    metadata={
                        "source": ev.get("source"),
                        "source_type": ev.get("source_type"),
                        "observed_at": ev.get("observed_at"),
                    },
                )
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                calls_used = llm_counter["calls"] - calls_before
                print(
                    json.dumps(
                        {
                            "ok": True,
                            "latency_ms": round(elapsed_ms, 3),
                            "llm_calls": calls_used,
                            "raw_output": res if isinstance(res, dict) else {"results": res},
                        },
                        default=str,
                    ),
                    flush=True,
                )
                continue

            if op == "answer":
                q = req["question"]
                q_text = str(q["text"])
                calls_before = llm_counter["calls"]
                t0 = time.perf_counter()
                try:
                    search_res = memory.search(q_text, user_id=user_id, top_k=top_k)
                except TypeError:
                    search_res = memory.search(q_text, user_id=user_id, limit=top_k)
                hits = _extract_results(search_res)
                memories = [
                    str(item.get("memory") or item.get("text") or "")
                    for item in hits
                    if isinstance(item, dict)
                ]
                memories = [m for m in memories if m]

                if not memories:
                    answer_text = "unknown"
                else:
                    context_block = "\n".join(f"- {m}" for m in memories[:top_k])
                    prompt = (
                        "Answer the question concisely using ONLY the retrieved memories below.\n"
                        "Return ONLY the short direct answer value (no extra explanation).\n\n"
                        f"Question: {q_text}\n\n"
                        f"Retrieved memories:\n{context_block}\n"
                    )
                    raw_ans = memory.llm.generate_response(
                        messages=[{"role": "user", "content": prompt}]
                    )
                    answer_text = str(raw_ans or "").strip()

                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                calls_used = llm_counter["calls"] - calls_before
                print(
                    json.dumps(
                        {
                            "ok": True,
                            "answer": answer_text,
                            "latency_ms": round(elapsed_ms, 3),
                            "llm_calls": calls_used,
                            "retrieved_context": memories[:top_k],
                            "raw_output": {"hits": hits},
                        },
                        default=str,
                    ),
                    flush=True,
                )
                continue

            print(json.dumps({"ok": False, "error": f"Unknown op: {op}"}), flush=True)

    except Exception as exc:
        print(json.dumps({"ok": False, "error": f"{type(exc).__name__}: {exc}"}), flush=True)
        sys.exit(1)
    finally:
        shutil.rmtree(tmp_root, ignore_errors=True)


if __name__ == "__main__":
    main()
