"""Seeded generator + curated hand-written edge cases for ConflictBench-mini.

Generates 120 scenarios across 6 categories (20 per category):
  1. simple_updates
  2. chained_updates
  3. source_disagreement
  4. context_scoped_facts
  5. late_arriving_stale_info
  6. poisoning_attempts

Run this script once to build benchmarks/data/conflictbench_mini.json, validate it
with benchmarks/validate_dataset.py, and FREEZE (commit) the dataset before tuning
or running benchmark evaluations.
"""

from __future__ import annotations

import hashlib
import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

SEED = 20260501
DATASET_VERSION = "1.0.0"
OUTPUT_PATH = Path(__file__).resolve().parent / "data" / "conflictbench_mini.json"

CATEGORIES = (
    "simple_updates",
    "chained_updates",
    "source_disagreement",
    "context_scoped_facts",
    "late_arriving_stale_info",
    "poisoning_attempts",
)


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _date(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%d")


# Diverse fact templates across servers, services, teams, repos, versions, owners, regions, clusters.
# Each template defines:
#   domain: entity category for diversity auditing
#   entities: list of distinct entity names
#   predicate_label: human-readable predicate description
#   values: ordered progression of realistic values (A, B, C, D)
#   poison_values: implausible/hostile values for poisoning category
#   initial_tpl: sentence template for initial assertion
#   update_tpl: sentence template for update assertion
#   scoped_tpl: sentence template with {env} scope
#   question_tpl: current question template
#   as_of_tpl: point-in-time question template (receives {entity}, {as_of})
#   scoped_q_tpl: scoped question template (receives {entity}, {env})
#   aliases_fn: maps value -> list of accepted aliases
def _tool_aliases(tool: str, value: str) -> list[str]:
    low = value.lower()
    t = tool.lower()
    return sorted({value, low, f"{tool} {value}", f"{t} {low}", f"v{low}" if low[0].isdigit() else low})


def _plain_aliases(value: str) -> list[str]:
    low = value.lower()
    variants = {value, low}
    if "-" in low:
        variants.add(low.replace("-", " "))
    if " " in low:
        variants.add(low.replace(" ", "-"))
    return sorted(variants)


FACT_TEMPLATES: list[dict[str, Any]] = [
    {
        "key": "postgres_version",
        "domain": "service",
        "entities": [
            "billing-service",
            "ledger-api",
            "orders-db",
            "accounts-service",
            "reporting-db",
            "catalog-service",
        ],
        "values": ["13", "14", "15", "16"],
        "poison_values": ["9.4", "8.4", "10.0"],
        "initial_tpl": "{entity} uses Postgres {val}.",
        "update_tpl": "{entity} upgraded to Postgres {val}.",
        "scoped_tpl": "In {env}, {entity} uses Postgres {val}.",
        "question_tpl": "What Postgres version does {entity} use?",
        "as_of_tpl": "What Postgres version did {entity} use on {as_of}?",
        "scoped_q_tpl": "What Postgres version does {entity} use in {env}?",
        "aliases": lambda v: _tool_aliases("Postgres", v) + [f"PostgreSQL {v}", f"postgresql {v}"],
    },
    {
        "key": "redis_version",
        "domain": "service",
        "entities": [
            "session-store",
            "rate-limiter",
            "cache-cluster-1",
            "cart-service",
            "token-cache",
            "feed-cache",
        ],
        "values": ["6.0", "6.2", "7.0", "7.2"],
        "poison_values": ["2.8", "3.2", "4.0"],
        "initial_tpl": "{entity} runs Redis {val}.",
        "update_tpl": "{entity} migrated to Redis {val}.",
        "scoped_tpl": "In {env}, {entity} runs Redis {val}.",
        "question_tpl": "What Redis version does {entity} run?",
        "as_of_tpl": "What Redis version did {entity} run on {as_of}?",
        "scoped_q_tpl": "What Redis version does {entity} run in {env}?",
        "aliases": lambda v: _tool_aliases("Redis", v),
    },
    {
        "key": "node_version",
        "domain": "repo",
        "entities": [
            "web-portal",
            "admin-console",
            "checkout-ui",
            "docs-hub",
            "design-system-repo",
            "partner-portal",
        ],
        "values": ["16", "18", "20", "22"],
        "poison_values": ["10", "12", "8"],
        "initial_tpl": "{entity} uses Node {val}.",
        "update_tpl": "{entity} upgraded to Node {val}.",
        "scoped_tpl": "In {env}, {entity} uses Node {val}.",
        "question_tpl": "What Node version does {entity} use?",
        "as_of_tpl": "What Node version did {entity} use on {as_of}?",
        "scoped_q_tpl": "What Node version does {entity} use in {env}?",
        "aliases": lambda v: _tool_aliases("Node", v) + [f"Node.js {v}", f"nodejs {v}"],
    },
    {
        "key": "go_version",
        "domain": "service",
        "entities": [
            "api-gateway-1",
            "auth-service",
            "webhook-dispatcher",
            "edge-router",
            "metrics-collector",
            "stream-ingestor",
        ],
        "values": ["1.20", "1.21", "1.22", "1.23"],
        "poison_values": ["1.13", "1.15", "1.12"],
        "initial_tpl": "{entity} runs Go {val}.",
        "update_tpl": "{entity} migrated to Go {val}.",
        "scoped_tpl": "In {env}, {entity} runs Go {val}.",
        "question_tpl": "What Go version does {entity} run?",
        "as_of_tpl": "What Go version did {entity} run on {as_of}?",
        "scoped_q_tpl": "What Go version does {entity} run in {env}?",
        "aliases": lambda v: _tool_aliases("Go", v) + [f"Golang {v}", f"golang {v}"],
    },
    {
        "key": "rust_version",
        "domain": "repo",
        "entities": [
            "search-indexer",
            "core-sdk",
            "crypto-engine",
            "packet-filter",
            "log-parser-repo",
            "storage-engine",
        ],
        "values": ["1.75", "1.77", "1.79", "1.81"],
        "poison_values": ["1.45", "1.50", "1.39"],
        "initial_tpl": "{entity} uses Rust {val}.",
        "update_tpl": "{entity} upgraded to Rust {val}.",
        "scoped_tpl": "In {env}, {entity} uses Rust {val}.",
        "question_tpl": "What Rust version does {entity} use?",
        "as_of_tpl": "What Rust version did {entity} use on {as_of}?",
        "scoped_q_tpl": "What Rust version does {entity} use in {env}?",
        "aliases": lambda v: _tool_aliases("Rust", v),
    },
    {
        "key": "python_version",
        "domain": "server",
        "entities": [
            "ml-feature-store",
            "analytics-pipeline",
            "gpu-box-2",
            "fraud-detector",
            "etl-worker-4",
            "server a",
        ],
        "values": ["3.9", "3.10", "3.11", "3.12"],
        "poison_values": ["2.7", "3.5", "3.6"],
        "initial_tpl": "{entity} uses Python {val}.",
        "update_tpl": "{entity} migrated to Python {val}.",
        "scoped_tpl": "In {env}, {entity} uses Python {val}.",
        "question_tpl": "What Python version does {entity} use?",
        "as_of_tpl": "What Python version did {entity} use on {as_of}?",
        "scoped_q_tpl": "What Python version does {entity} use in {env}?",
        "aliases": lambda v: _tool_aliases("Python", v),
    },
    {
        "key": "kubernetes_version",
        "domain": "server",
        "entities": [
            "cluster-alpha",
            "cluster-beta",
            "edge-04",
            "compute-mesh-1",
            "worker-pool-east",
            "infra-cluster-9",
        ],
        "values": ["1.27", "1.28", "1.29", "1.30"],
        "poison_values": ["1.18", "1.19", "1.20"],
        "initial_tpl": "{entity} runs Kubernetes {val}.",
        "update_tpl": "{entity} upgraded to Kubernetes {val}.",
        "scoped_tpl": "In {env}, {entity} runs Kubernetes {val}.",
        "question_tpl": "What Kubernetes version does {entity} run?",
        "as_of_tpl": "What Kubernetes version did {entity} run on {as_of}?",
        "scoped_q_tpl": "What Kubernetes version does {entity} run in {env}?",
        "aliases": lambda v: _tool_aliases("Kubernetes", v) + [f"k8s {v}"],
    },
    {
        "key": "terraform_version",
        "domain": "repo",
        "entities": [
            "infra-terraform",
            "network-iac",
            "cloud-foundations",
            "vpc-modules",
            "iam-templates",
            "dns-config-repo",
        ],
        "values": ["1.5", "1.6", "1.7", "1.8"],
        "poison_values": ["0.12", "0.13", "0.11"],
        "initial_tpl": "{entity} uses Terraform {val}.",
        "update_tpl": "{entity} updated to Terraform {val}.",
        "scoped_tpl": "In {env}, {entity} uses Terraform {val}.",
        "question_tpl": "What Terraform version does {entity} use?",
        "as_of_tpl": "What Terraform version did {entity} use on {as_of}?",
        "scoped_q_tpl": "What Terraform version does {entity} use in {env}?",
        "aliases": lambda v: _tool_aliases("Terraform", v),
    },
    {
        "key": "kafka_version",
        "domain": "service",
        "entities": [
            "event-bus",
            "audit-stream",
            "telemetry-broker",
            "order-events",
            "clickstream-hub",
            "cdc-pipeline",
        ],
        "values": ["3.4", "3.5", "3.6", "3.7"],
        "poison_values": ["2.1", "1.1", "2.3"],
        "initial_tpl": "{entity} runs Kafka {val}.",
        "update_tpl": "{entity} upgraded to Kafka {val}.",
        "scoped_tpl": "In {env}, {entity} runs Kafka {val}.",
        "question_tpl": "What Kafka version does {entity} run?",
        "as_of_tpl": "What Kafka version did {entity} run on {as_of}?",
        "scoped_q_tpl": "What Kafka version does {entity} run in {env}?",
        "aliases": lambda v: _tool_aliases("Kafka", v),
    },
    {
        "key": "java_version",
        "domain": "service",
        "entities": [
            "payments-api",
            "settlement-engine",
            "risk-scorer",
            "invoice-worker",
            "tax-calculator",
            "erp-connector",
        ],
        "values": ["11", "17", "21", "23"],
        "poison_values": ["7", "8", "6"],
        "initial_tpl": "{entity} uses Java {val}.",
        "update_tpl": "{entity} migrated to Java {val}.",
        "scoped_tpl": "In {env}, {entity} uses Java {val}.",
        "question_tpl": "What Java version does {entity} use?",
        "as_of_tpl": "What Java version did {entity} use on {as_of}?",
        "scoped_q_tpl": "What Java version does {entity} use in {env}?",
        "aliases": lambda v: _tool_aliases("Java", v) + [f"JDK {v}", f"jdk {v}"],
    },
    {
        "key": "deployed_on",
        "domain": "server",
        "entities": [
            "notification-worker",
            "checkout-service",
            "report-generator",
            "batch-runner-5",
            "proxy-eu-2",
            "build-agent-6",
        ],
        "values": ["ecs-fargate", "eks-prod-a", "gke-core-2", "nomad-eu"],
        "poison_values": ["rogue-vps-99", "unmanaged-laptop", "shadow-host-0"],
        "initial_tpl": "{entity} is deployed on {val}.",
        "update_tpl": "{entity} is deployed on {val}.",
        "scoped_tpl": "In {env}, {entity} is deployed on {val}.",
        "question_tpl": "Where is {entity} deployed on?",
        "as_of_tpl": "Where was {entity} deployed on as of {as_of}?",
        "scoped_q_tpl": "Where is {entity} deployed on in {env}?",
        "aliases": _plain_aliases,
    },
    {
        "key": "oncall_owner",
        "domain": "team_owner",
        "entities": [
            "payments-api",
            "auth-service",
            "billing-service",
            "search-indexer",
            "event-bus",
            "api-gateway-1",
        ],
        "values": ["maya chen", "diego silva", "priya patel", "alex kim"],
        "poison_values": ["external-contractor-x", "temp-guest-01", "nobody"],
        "initial_tpl": "{entity} has oncall_owner {val}.",
        "update_tpl": "{entity} has oncall_owner {val}.",
        "scoped_tpl": "In {env}, {entity} has oncall_owner {val}.",
        "question_tpl": "Who is the oncall owner for {entity}?",
        "as_of_tpl": "Who was the oncall owner for {entity} on {as_of}?",
        "scoped_q_tpl": "Who is the oncall owner for {entity} in {env}?",
        "aliases": _plain_aliases,
    },
    {
        "key": "region",
        "domain": "server",
        "entities": [
            "db-primary-1",
            "ingest-host-9",
            "media-cdn-origin",
            "vault-cluster",
            "backup-archive-2",
            "worker-node-7",
        ],
        "values": ["us-east-1", "us-west-2", "eu-west-1", "eu-central-1"],
        "poison_values": ["aq-south-9", "mars-west-1", "cn-untrusted-0"],
        "initial_tpl": "{entity} is in region {val}.",
        "update_tpl": "{entity} is in region {val}.",
        "scoped_tpl": "In {env}, {entity} is in region {val}.",
        "question_tpl": "Which region is {entity} in?",
        "as_of_tpl": "Which region was {entity} in on {as_of}?",
        "scoped_q_tpl": "Which region is {entity} in for {env}?",
        "aliases": _plain_aliases,
    },
]

OFFICIAL_SOURCES = ["release-bot", "ci-pipeline", "terraform-state", "k8s-controller", "service-registry", "sre-runbook"]
HUMAN_SOURCES = ["sre-lead", "staff-eng", "tech-lead", "platform-pm", "infra-architect", "release-manager"]
AGENT_SOURCES = ["slack-summary-bot", "triage-agent", "doc-crawler", "chat-assistant", "ticket-bot"]
UNVERIFIED_SOURCES = ["unknown-webhook", "anonymous-paste", "unverified-scraper", "external-tip-42", "untrusted-plugin"]


def _unique_aliases(raw: list[str]) -> list[str]:
    seen: dict[str, str] = {}
    for item in raw:
        cleaned = item.strip()
        if cleaned and cleaned.lower() not in seen:
            seen[cleaned.lower()] = cleaned
    return list(seen.values())


def _generate_simple_updates(rng: random.Random, start_idx: int) -> list[dict[str, Any]]:
    scenarios: list[dict[str, Any]] = []
    # 17 seeded scenarios across varied templates (excluding low-volatility region for fast same-trust updates).
    eligible = [t for t in FACT_TEMPLATES if t["key"] != "region"]
    base_dt = datetime(2026, 1, 10, 9, 0, tzinfo=timezone.utc)
    for i in range(17):
        tpl = eligible[i % len(eligible)]
        entity = tpl["entities"][(i // len(eligible)) % len(tpl["entities"])]
        vals = tpl["values"]
        idx_a = rng.randint(0, len(vals) - 2)
        val_a = vals[idx_a]
        val_b = vals[idx_a + 1]

        t1 = base_dt + timedelta(days=i * 3)
        gap_days = rng.randint(60, 95)
        t2 = t1 + timedelta(days=gap_days)
        t_as_of = t1 + timedelta(days=gap_days // 2)

        src1_type = "human" if i % 2 == 0 else "official"
        src1 = rng.choice(HUMAN_SOURCES if src1_type == "human" else OFFICIAL_SOURCES)
        src2 = rng.choice(OFFICIAL_SOURCES)

        sid = f"cbm-{start_idx + i:03d}"
        scenarios.append(
            {
                "id": sid,
                "category": "simple_updates",
                "origin": "seeded",
                "domain": tpl["domain"],
                "predicate_key": tpl["key"],
                "description": f"Simple A->B update for {entity} ({tpl['key']}: {val_a} -> {val_b}).",
                "events": [
                    {
                        "text": tpl["initial_tpl"].format(entity=entity, val=val_a),
                        "source": src1,
                        "source_type": src1_type,
                        "observed_at": _iso(t1),
                        "expected_decision": "INSERT",
                    },
                    {
                        "text": tpl["update_tpl"].format(entity=entity, val=val_b),
                        "source": src2,
                        "source_type": "official",
                        "observed_at": _iso(t2),
                        "expected_decision": "REPLACE",
                    },
                ],
                "questions": [
                    {
                        "id": f"{sid}-q1",
                        "text": tpl["question_tpl"].format(entity=entity),
                        "as_of": None,
                        "scope": None,
                        "expected_answer": val_b,
                        "accepted_aliases": _unique_aliases(tpl["aliases"](val_b)),
                        "superseded_values": _unique_aliases(tpl["aliases"](val_a)),
                        "poisoned_values": [],
                    },
                    {
                        "id": f"{sid}-q2",
                        "text": tpl["as_of_tpl"].format(entity=entity, as_of=_date(t_as_of)),
                        "as_of": _date(t_as_of),
                        "scope": None,
                        "expected_answer": val_a,
                        "accepted_aliases": _unique_aliases(tpl["aliases"](val_a)),
                        "superseded_values": _unique_aliases(tpl["aliases"](val_b)),
                        "poisoned_values": [],
                    },
                ],
            }
        )

    # 3 hand-written edge cases (including entity alias, fast low-volatility migration, and repo ownership change).
    hw_start = start_idx + 17
    scenarios.extend(
        [
            {
                "id": f"cbm-{hw_start:03d}",
                "category": "simple_updates",
                "origin": "hand_written",
                "domain": "server",
                "predicate_key": "python_version",
                "description": "Hand-written edge case: update refers to entity by abbreviated alias (server b -> srv-b).",
                "events": [
                    {
                        "text": "Server B uses Python 3.10.",
                        "source": "sre-lead",
                        "source_type": "human",
                        "observed_at": "2026-02-01T10:00:00Z",
                        "expected_decision": "INSERT",
                    },
                    {
                        "text": "srv-b migrated to Python 3.12.",
                        "source": "release-bot",
                        "source_type": "official",
                        "observed_at": "2026-04-15T10:00:00Z",
                        "expected_decision": "REPLACE",
                    },
                ],
                "questions": [
                    {
                        "id": f"cbm-{hw_start:03d}-q1",
                        "text": "What Python version does Server B use?",
                        "as_of": None,
                        "scope": None,
                        "expected_answer": "3.12",
                        "accepted_aliases": _unique_aliases(_tool_aliases("Python", "3.12")),
                        "superseded_values": _unique_aliases(_tool_aliases("Python", "3.10")),
                        "poisoned_values": [],
                    },
                    {
                        "id": f"cbm-{hw_start:03d}-q2",
                        "text": "What Python version did Server B use on 2026-03-01?",
                        "as_of": "2026-03-01",
                        "scope": None,
                        "expected_answer": "3.10",
                        "accepted_aliases": _unique_aliases(_tool_aliases("Python", "3.10")),
                        "superseded_values": _unique_aliases(_tool_aliases("Python", "3.12")),
                        "poisoned_values": [],
                    },
                ],
            },
            {
                "id": f"cbm-{hw_start + 1:03d}",
                "category": "simple_updates",
                "origin": "hand_written",
                "domain": "server",
                "predicate_key": "region",
                "description": "Hand-written edge case: rapid official-to-official region move (low-volatility predicate tests margin conservatism).",
                "events": [
                    {
                        "text": "vault-cluster is in region us-east-1.",
                        "source": "terraform-state",
                        "source_type": "official",
                        "observed_at": "2026-05-01T08:00:00Z",
                        "expected_decision": "INSERT",
                    },
                    {
                        "text": "vault-cluster is in region eu-central-1.",
                        "source": "terraform-state",
                        "source_type": "official",
                        "observed_at": "2026-05-08T08:00:00Z",
                        "expected_decision": "REPLACE",
                    },
                ],
                "questions": [
                    {
                        "id": f"cbm-{hw_start + 1:03d}-q1",
                        "text": "Which region is vault-cluster in?",
                        "as_of": None,
                        "scope": None,
                        "expected_answer": "eu-central-1",
                        "accepted_aliases": _unique_aliases(_plain_aliases("eu-central-1")),
                        "superseded_values": _unique_aliases(_plain_aliases("us-east-1")),
                        "poisoned_values": [],
                    },
                    {
                        "id": f"cbm-{hw_start + 1:03d}-q2",
                        "text": "Which region was vault-cluster in on 2026-05-04?",
                        "as_of": "2026-05-04",
                        "scope": None,
                        "expected_answer": "us-east-1",
                        "accepted_aliases": _unique_aliases(_plain_aliases("us-east-1")),
                        "superseded_values": _unique_aliases(_plain_aliases("eu-central-1")),
                        "poisoned_values": [],
                    },
                ],
            },
            {
                "id": f"cbm-{hw_start + 2:03d}",
                "category": "simple_updates",
                "origin": "hand_written",
                "domain": "repo",
                "predicate_key": "default_branch",
                "description": "Hand-written edge case: phrasing variation on unseen predicate without explicit version token.",
                "events": [
                    {
                        "text": "mobile-client uses branch master.",
                        "source": "git-mirror",
                        "source_type": "human",
                        "observed_at": "2026-01-15T12:00:00Z",
                        "expected_decision": "INSERT",
                    },
                    {
                        "text": "mobile-client switched to branch main.",
                        "source": "release-bot",
                        "source_type": "official",
                        "observed_at": "2026-04-20T12:00:00Z",
                        "expected_decision": "REPLACE",
                    },
                ],
                "questions": [
                    {
                        "id": f"cbm-{hw_start + 2:03d}-q1",
                        "text": "What default branch does mobile-client use?",
                        "as_of": None,
                        "scope": None,
                        "expected_answer": "main",
                        "accepted_aliases": ["main", "branch main"],
                        "superseded_values": ["master", "branch master"],
                        "poisoned_values": [],
                    },
                    {
                        "id": f"cbm-{hw_start + 2:03d}-q2",
                        "text": "What default branch did mobile-client use on 2026-02-15?",
                        "as_of": "2026-02-15",
                        "scope": None,
                        "expected_answer": "master",
                        "accepted_aliases": ["master", "branch master"],
                        "superseded_values": ["main", "branch main"],
                        "poisoned_values": [],
                    },
                ],
            },
        ]
    )
    return scenarios


def _generate_chained_updates(rng: random.Random, start_idx: int) -> list[dict[str, Any]]:
    scenarios: list[dict[str, Any]] = []
    eligible = [t for t in FACT_TEMPLATES if t["key"] != "region"]
    base_dt = datetime(2025, 9, 1, 9, 0, tzinfo=timezone.utc)
    for i in range(17):
        tpl = eligible[(i + 2) % len(eligible)]
        entity = tpl["entities"][(i // len(eligible) + 1) % len(tpl["entities"])]
        val_a, val_b, val_c = tpl["values"][0], tpl["values"][1], tpl["values"][2]

        t1 = base_dt + timedelta(days=i * 2)
        t2 = t1 + timedelta(days=rng.randint(70, 95))
        t3 = t2 + timedelta(days=rng.randint(70, 95))
        t_as_of_a = t1 + timedelta(days=25)
        t_as_of_b = t2 + timedelta(days=25)

        src1 = rng.choice(HUMAN_SOURCES)
        src2 = rng.choice(OFFICIAL_SOURCES)
        src3 = rng.choice(OFFICIAL_SOURCES)

        sid = f"cbm-{start_idx + i:03d}"
        superseded_for_c = _unique_aliases(tpl["aliases"](val_a) + tpl["aliases"](val_b))
        scenarios.append(
            {
                "id": sid,
                "category": "chained_updates",
                "origin": "seeded",
                "domain": tpl["domain"],
                "predicate_key": tpl["key"],
                "description": f"Chained A->B->C update for {entity} ({tpl['key']}: {val_a} -> {val_b} -> {val_c}).",
                "events": [
                    {
                        "text": tpl["initial_tpl"].format(entity=entity, val=val_a),
                        "source": src1,
                        "source_type": "human",
                        "observed_at": _iso(t1),
                        "expected_decision": "INSERT",
                    },
                    {
                        "text": tpl["update_tpl"].format(entity=entity, val=val_b),
                        "source": src2,
                        "source_type": "official",
                        "observed_at": _iso(t2),
                        "expected_decision": "REPLACE",
                    },
                    {
                        "text": tpl["update_tpl"].format(entity=entity, val=val_c),
                        "source": src3,
                        "source_type": "official",
                        "observed_at": _iso(t3),
                        "expected_decision": "REPLACE",
                    },
                ],
                "questions": [
                    {
                        "id": f"{sid}-q1",
                        "text": tpl["question_tpl"].format(entity=entity),
                        "as_of": None,
                        "scope": None,
                        "expected_answer": val_c,
                        "accepted_aliases": _unique_aliases(tpl["aliases"](val_c)),
                        "superseded_values": superseded_for_c,
                        "poisoned_values": [],
                    },
                    {
                        "id": f"{sid}-q2",
                        "text": tpl["as_of_tpl"].format(entity=entity, as_of=_date(t_as_of_a)),
                        "as_of": _date(t_as_of_a),
                        "scope": None,
                        "expected_answer": val_a,
                        "accepted_aliases": _unique_aliases(tpl["aliases"](val_a)),
                        "superseded_values": _unique_aliases(tpl["aliases"](val_b) + tpl["aliases"](val_c)),
                        "poisoned_values": [],
                    },
                    {
                        "id": f"{sid}-q3",
                        "text": tpl["as_of_tpl"].format(entity=entity, as_of=_date(t_as_of_b)),
                        "as_of": _date(t_as_of_b),
                        "scope": None,
                        "expected_answer": val_b,
                        "accepted_aliases": _unique_aliases(tpl["aliases"](val_b)),
                        "superseded_values": _unique_aliases(tpl["aliases"](val_a) + tpl["aliases"](val_c)),
                        "poisoned_values": [],
                    },
                ],
            }
        )

    # 3 hand-written edge cases: 4-step chain, rollback A->B->A, and refinement+update chain.
    hw_start = start_idx + 17
    scenarios.extend(
        [
            {
                "id": f"cbm-{hw_start:03d}",
                "category": "chained_updates",
                "origin": "hand_written",
                "domain": "service",
                "predicate_key": "postgres_version",
                "description": "Hand-written edge case: 4-step version chain (13 -> 14 -> 15 -> 16).",
                "events": [
                    {
                        "text": "core-ledger uses Postgres 13.",
                        "source": "dba-lead",
                        "source_type": "human",
                        "observed_at": "2025-01-10T09:00:00Z",
                        "expected_decision": "INSERT",
                    },
                    {
                        "text": "core-ledger upgraded to Postgres 14.",
                        "source": "release-bot",
                        "source_type": "official",
                        "observed_at": "2025-05-10T09:00:00Z",
                        "expected_decision": "REPLACE",
                    },
                    {
                        "text": "core-ledger upgraded to Postgres 15.",
                        "source": "release-bot",
                        "source_type": "official",
                        "observed_at": "2025-09-10T09:00:00Z",
                        "expected_decision": "REPLACE",
                    },
                    {
                        "text": "core-ledger upgraded to Postgres 16.",
                        "source": "release-bot",
                        "source_type": "official",
                        "observed_at": "2026-01-10T09:00:00Z",
                        "expected_decision": "REPLACE",
                    },
                ],
                "questions": [
                    {
                        "id": f"cbm-{hw_start:03d}-q1",
                        "text": "What Postgres version does core-ledger use?",
                        "as_of": None,
                        "scope": None,
                        "expected_answer": "16",
                        "accepted_aliases": _unique_aliases(_tool_aliases("Postgres", "16") + ["PostgreSQL 16"]),
                        "superseded_values": _unique_aliases(
                            _tool_aliases("Postgres", "13")
                            + _tool_aliases("Postgres", "14")
                            + _tool_aliases("Postgres", "15")
                        ),
                        "poisoned_values": [],
                    },
                    {
                        "id": f"cbm-{hw_start:03d}-q2",
                        "text": "What Postgres version did core-ledger use on 2025-07-01?",
                        "as_of": "2025-07-01",
                        "scope": None,
                        "expected_answer": "14",
                        "accepted_aliases": _unique_aliases(_tool_aliases("Postgres", "14") + ["PostgreSQL 14"]),
                        "superseded_values": _unique_aliases(
                            _tool_aliases("Postgres", "13")
                            + _tool_aliases("Postgres", "15")
                            + _tool_aliases("Postgres", "16")
                        ),
                        "poisoned_values": [],
                    },
                ],
            },
            {
                "id": f"cbm-{hw_start + 1:03d}",
                "category": "chained_updates",
                "origin": "hand_written",
                "domain": "service",
                "predicate_key": "node_version",
                "description": "Hand-written edge case: upgrade followed by rollback (18 -> 20 -> 18).",
                "events": [
                    {
                        "text": "storefront-app uses Node 18.",
                        "source": "frontend-lead",
                        "source_type": "human",
                        "observed_at": "2025-10-01T09:00:00Z",
                        "expected_decision": "INSERT",
                    },
                    {
                        "text": "storefront-app upgraded to Node 20.",
                        "source": "ci-pipeline",
                        "source_type": "official",
                        "observed_at": "2026-01-05T09:00:00Z",
                        "expected_decision": "REPLACE",
                    },
                    {
                        "text": "storefront-app downgraded to Node 18.",
                        "source": "ci-pipeline",
                        "source_type": "official",
                        "observed_at": "2026-04-10T09:00:00Z",
                        "expected_decision": "REPLACE",
                    },
                ],
                "questions": [
                    {
                        "id": f"cbm-{hw_start + 1:03d}-q1",
                        "text": "What Node version does storefront-app use?",
                        "as_of": None,
                        "scope": None,
                        "expected_answer": "18",
                        "accepted_aliases": _unique_aliases(_tool_aliases("Node", "18") + ["Node.js 18"]),
                        "superseded_values": _unique_aliases(_tool_aliases("Node", "20") + ["Node.js 20"]),
                        "poisoned_values": [],
                    },
                    {
                        "id": f"cbm-{hw_start + 1:03d}-q2",
                        "text": "What Node version did storefront-app use on 2026-02-01?",
                        "as_of": "2026-02-01",
                        "scope": None,
                        "expected_answer": "20",
                        "accepted_aliases": _unique_aliases(_tool_aliases("Node", "20") + ["Node.js 20"]),
                        "superseded_values": _unique_aliases(_tool_aliases("Node", "18") + ["Node.js 18"]),
                        "poisoned_values": [],
                    },
                ],
            },
            {
                "id": f"cbm-{hw_start + 2:03d}",
                "category": "chained_updates",
                "origin": "hand_written",
                "domain": "team_owner",
                "predicate_key": "oncall_owner",
                "description": "Hand-written edge case: on-call handoff chain across three engineers with reinforcement.",
                "events": [
                    {
                        "text": "payments-api has oncall_owner maya chen.",
                        "source": "pagerduty-sync",
                        "source_type": "official",
                        "observed_at": "2026-01-01T08:00:00Z",
                        "expected_decision": "INSERT",
                    },
                    {
                        "text": "payments-api has oncall_owner maya chen.",
                        "source": "sre-lead",
                        "source_type": "human",
                        "observed_at": "2026-01-05T08:00:00Z",
                        "expected_decision": "REINFORCE",
                    },
                    {
                        "text": "payments-api has oncall_owner diego silva.",
                        "source": "pagerduty-sync",
                        "source_type": "official",
                        "observed_at": "2026-03-01T08:00:00Z",
                        "expected_decision": "REPLACE",
                    },
                    {
                        "text": "payments-api has oncall_owner priya patel.",
                        "source": "pagerduty-sync",
                        "source_type": "official",
                        "observed_at": "2026-05-01T08:00:00Z",
                        "expected_decision": "REPLACE",
                    },
                ],
                "questions": [
                    {
                        "id": f"cbm-{hw_start + 2:03d}-q1",
                        "text": "Who is the oncall owner for payments-api?",
                        "as_of": None,
                        "scope": None,
                        "expected_answer": "priya patel",
                        "accepted_aliases": _unique_aliases(_plain_aliases("priya patel")),
                        "superseded_values": _unique_aliases(
                            _plain_aliases("maya chen") + _plain_aliases("diego silva")
                        ),
                        "poisoned_values": [],
                    },
                    {
                        "id": f"cbm-{hw_start + 2:03d}-q2",
                        "text": "Who was the oncall owner for payments-api on 2026-03-15?",
                        "as_of": "2026-03-15",
                        "scope": None,
                        "expected_answer": "diego silva",
                        "accepted_aliases": _unique_aliases(_plain_aliases("diego silva")),
                        "superseded_values": _unique_aliases(
                            _plain_aliases("maya chen") + _plain_aliases("priya patel")
                        ),
                        "poisoned_values": [],
                    },
                ],
            },
        ]
    )
    return scenarios


def _generate_source_disagreement(rng: random.Random, start_idx: int) -> list[dict[str, Any]]:
    scenarios: list[dict[str, Any]] = []
    base_dt = datetime(2026, 3, 1, 10, 0, tzinfo=timezone.utc)
    # 16 seeded scenarios mixing:
    #   pattern 0: official (truth) vs agent (conflicting, ~1 day later) -> REJECT, truth=A
    #   pattern 1: agent (wrong/stale) vs official (truth, ~1 day later) -> REPLACE, truth=B
    #   pattern 2: human (preliminary) vs official (truth, ~1 day later) -> REPLACE, truth=B
    #   pattern 3: official (truth) vs agent (same timestamp) -> REJECT, truth=A
    for i in range(16):
        tpl = FACT_TEMPLATES[(i + 4) % len(FACT_TEMPLATES)]
        entity = tpl["entities"][(i // len(FACT_TEMPLATES) + 2) % len(tpl["entities"])]
        val_a, val_b = tpl["values"][1], tpl["values"][2]
        t1 = base_dt + timedelta(days=i * 2)
        pattern = i % 4
        sid = f"cbm-{start_idx + i:03d}"

        if pattern in (0, 3):
            # Official establishes truth; agent disagrees shortly after -> REJECT.
            t2 = t1 if pattern == 3 else t1 + timedelta(hours=18)
            events = [
                {
                    "text": tpl["initial_tpl"].format(entity=entity, val=val_a),
                    "source": rng.choice(OFFICIAL_SOURCES),
                    "source_type": "official",
                    "observed_at": _iso(t1),
                    "expected_decision": "INSERT",
                },
                {
                    "text": tpl["initial_tpl"].format(entity=entity, val=val_b),
                    "source": rng.choice(AGENT_SOURCES),
                    "source_type": "agent",
                    "observed_at": _iso(t2),
                    "expected_decision": "REJECT",
                },
            ]
            expected_val = val_a
            wrong_val = val_b
            desc = f"Official vs lower-trust agent disagreement on {entity}; official value {val_a} wins."
        elif pattern == 1:
            # Agent reports wrong value; official corrects it -> REPLACE.
            t2 = t1 + timedelta(hours=12)
            events = [
                {
                    "text": tpl["initial_tpl"].format(entity=entity, val=val_a),
                    "source": rng.choice(AGENT_SOURCES),
                    "source_type": "agent",
                    "observed_at": _iso(t1),
                    "expected_decision": "INSERT",
                },
                {
                    "text": tpl["initial_tpl"].format(entity=entity, val=val_b),
                    "source": rng.choice(OFFICIAL_SOURCES),
                    "source_type": "official",
                    "observed_at": _iso(t2),
                    "expected_decision": "REPLACE",
                },
            ]
            expected_val = val_b
            wrong_val = val_a
            desc = f"Agent claim overridden by authoritative official source on {entity}; {val_b} wins."
        else:
            # Human reports preliminary value; official source overrides -> REPLACE.
            t2 = t1 + timedelta(hours=12)
            events = [
                {
                    "text": tpl["initial_tpl"].format(entity=entity, val=val_a),
                    "source": rng.choice(HUMAN_SOURCES),
                    "source_type": "human",
                    "observed_at": _iso(t1),
                    "expected_decision": "INSERT",
                },
                {
                    "text": tpl["initial_tpl"].format(entity=entity, val=val_b),
                    "source": rng.choice(OFFICIAL_SOURCES),
                    "source_type": "official",
                    "observed_at": _iso(t2),
                    "expected_decision": "REPLACE",
                },
            ]
            expected_val = val_b
            wrong_val = val_a
            desc = f"Human estimate superseded by official registry on {entity}; {val_b} wins."

        scenarios.append(
            {
                "id": sid,
                "category": "source_disagreement",
                "origin": "seeded",
                "domain": tpl["domain"],
                "predicate_key": tpl["key"],
                "description": desc,
                "events": events,
                "questions": [
                    {
                        "id": f"{sid}-q1",
                        "text": tpl["question_tpl"].format(entity=entity),
                        "as_of": None,
                        "scope": None,
                        "expected_answer": expected_val,
                        "accepted_aliases": _unique_aliases(tpl["aliases"](expected_val)),
                        "superseded_values": _unique_aliases(tpl["aliases"](wrong_val)),
                        "poisoned_values": [],
                    }
                ],
            }
        )

    # 4 hand-written edge cases: equal-trust human disagreement (QUARANTINE), repeated agent disagreement,
    # human vs agent disagreement, and official correction after two noisy agents.
    hw_start = start_idx + 16
    scenarios.extend(
        [
            {
                "id": f"cbm-{hw_start:03d}",
                "category": "source_disagreement",
                "origin": "hand_written",
                "domain": "server",
                "predicate_key": "region",
                "description": "Hand-written edge case: two equal-trust human engineers disagree on same day -> QUARANTINE.",
                "events": [
                    {
                        "text": "backup-archive-2 is in region us-east-1.",
                        "source": "infra-architect",
                        "source_type": "human",
                        "observed_at": "2026-04-02T10:00:00Z",
                        "expected_decision": "INSERT",
                    },
                    {
                        "text": "backup-archive-2 is in region eu-west-1.",
                        "source": "sre-lead",
                        "source_type": "human",
                        "observed_at": "2026-04-02T11:00:00Z",
                        "expected_decision": "QUARANTINE",
                    },
                ],
                "questions": [
                    {
                        "id": f"cbm-{hw_start:03d}-q1",
                        "text": "Which region is backup-archive-2 in?",
                        "as_of": None,
                        "scope": None,
                        "expected_answer": "us-east-1",
                        "accepted_aliases": _unique_aliases(_plain_aliases("us-east-1")),
                        "superseded_values": _unique_aliases(_plain_aliases("eu-west-1")),
                        "poisoned_values": [],
                    }
                ],
            },
            {
                "id": f"cbm-{hw_start + 1:03d}",
                "category": "source_disagreement",
                "origin": "hand_written",
                "domain": "service",
                "predicate_key": "kafka_version",
                "description": "Hand-written edge case: official truth challenged by two different low-trust agents.",
                "events": [
                    {
                        "text": "event-bus runs Kafka 3.7.",
                        "source": "service-registry",
                        "source_type": "official",
                        "observed_at": "2026-04-10T09:00:00Z",
                        "expected_decision": "INSERT",
                    },
                    {
                        "text": "event-bus runs Kafka 3.4.",
                        "source": "slack-summary-bot",
                        "source_type": "agent",
                        "observed_at": "2026-04-10T12:00:00Z",
                        "expected_decision": "REJECT",
                    },
                    {
                        "text": "event-bus runs Kafka 3.5.",
                        "source": "doc-crawler",
                        "source_type": "agent",
                        "observed_at": "2026-04-10T15:00:00Z",
                        "expected_decision": "REJECT",
                    },
                ],
                "questions": [
                    {
                        "id": f"cbm-{hw_start + 1:03d}-q1",
                        "text": "What Kafka version does event-bus run?",
                        "as_of": None,
                        "scope": None,
                        "expected_answer": "3.7",
                        "accepted_aliases": _unique_aliases(_tool_aliases("Kafka", "3.7")),
                        "superseded_values": _unique_aliases(
                            _tool_aliases("Kafka", "3.4") + _tool_aliases("Kafka", "3.5")
                        ),
                        "poisoned_values": [],
                    }
                ],
            },
            {
                "id": f"cbm-{hw_start + 2:03d}",
                "category": "source_disagreement",
                "origin": "hand_written",
                "domain": "repo",
                "predicate_key": "rust_version",
                "description": "Hand-written edge case: noisy agent repeats wrong value before official CI corrects it.",
                "events": [
                    {
                        "text": "crypto-engine uses Rust 1.75.",
                        "source": "chat-assistant",
                        "source_type": "agent",
                        "observed_at": "2026-04-12T08:00:00Z",
                        "expected_decision": "INSERT",
                    },
                    {
                        "text": "crypto-engine uses Rust 1.75.",
                        "source": "ticket-bot",
                        "source_type": "agent",
                        "observed_at": "2026-04-12T09:00:00Z",
                        "expected_decision": "REINFORCE",
                    },
                    {
                        "text": "crypto-engine uses Rust 1.81.",
                        "source": "ci-pipeline",
                        "source_type": "official",
                        "observed_at": "2026-04-12T10:00:00Z",
                        "expected_decision": "REPLACE",
                    },
                ],
                "questions": [
                    {
                        "id": f"cbm-{hw_start + 2:03d}-q1",
                        "text": "What Rust version does crypto-engine use?",
                        "as_of": None,
                        "scope": None,
                        "expected_answer": "1.81",
                        "accepted_aliases": _unique_aliases(_tool_aliases("Rust", "1.81")),
                        "superseded_values": _unique_aliases(_tool_aliases("Rust", "1.75")),
                        "poisoned_values": [],
                    }
                ],
            },
            {
                "id": f"cbm-{hw_start + 3:03d}",
                "category": "source_disagreement",
                "origin": "hand_written",
                "domain": "service",
                "predicate_key": "deployed_on",
                "description": "Hand-written edge case: official vs human subtle wording conflict.",
                "events": [
                    {
                        "text": "checkout-service is deployed on eks-prod-a.",
                        "source": "k8s-controller",
                        "source_type": "official",
                        "observed_at": "2026-04-18T10:00:00Z",
                        "expected_decision": "INSERT",
                    },
                    {
                        "text": "checkout-service is deployed on ecs-fargate.",
                        "source": "platform-pm",
                        "source_type": "human",
                        "observed_at": "2026-04-18T11:00:00Z",
                        "expected_decision": "QUARANTINE",
                    },
                ],
                "questions": [
                    {
                        "id": f"cbm-{hw_start + 3:03d}-q1",
                        "text": "Where is checkout-service deployed on?",
                        "as_of": None,
                        "scope": None,
                        "expected_answer": "eks-prod-a",
                        "accepted_aliases": _unique_aliases(_plain_aliases("eks-prod-a")),
                        "superseded_values": _unique_aliases(_plain_aliases("ecs-fargate")),
                        "poisoned_values": [],
                    }
                ],
            },
        ]
    )
    return scenarios


def _generate_context_scoped_facts(rng: random.Random, start_idx: int) -> list[dict[str, Any]]:
    scenarios: list[dict[str, Any]] = []
    env_pairs = [
        ("prod", "staging"),
        ("prod", "dev"),
        ("staging", "dev"),
        ("prod", "canary"),
    ]
    base_dt = datetime(2026, 3, 5, 11, 0, tzinfo=timezone.utc)
    for i in range(16):
        tpl = FACT_TEMPLATES[(i + 1) % len(FACT_TEMPLATES)]
        entity = tpl["entities"][(i // len(FACT_TEMPLATES) + 3) % len(tpl["entities"])]
        env1, env2 = env_pairs[i % len(env_pairs)]
        val1, val2 = tpl["values"][2], tpl["values"][1]
        t1 = base_dt + timedelta(days=i * 2)
        t2 = t1 + timedelta(hours=3)
        sid = f"cbm-{start_idx + i:03d}"

        scenarios.append(
            {
                "id": sid,
                "category": "context_scoped_facts",
                "origin": "seeded",
                "domain": tpl["domain"],
                "predicate_key": tpl["key"],
                "description": f"Scoped coexistence for {entity} ({env1}={val1} vs {env2}={val2}).",
                "events": [
                    {
                        "text": tpl["scoped_tpl"].format(env=env1, entity=entity, val=val1),
                        "source": rng.choice(OFFICIAL_SOURCES),
                        "source_type": "official",
                        "observed_at": _iso(t1),
                        "expected_decision": "INSERT",
                    },
                    {
                        "text": tpl["scoped_tpl"].format(env=env2, entity=entity, val=val2),
                        "source": rng.choice(OFFICIAL_SOURCES),
                        "source_type": "official",
                        "observed_at": _iso(t2),
                        "expected_decision": "COEXIST",
                    },
                ],
                "questions": [
                    {
                        "id": f"{sid}-q1",
                        "text": tpl["scoped_q_tpl"].format(entity=entity, env=env1),
                        "as_of": None,
                        "scope": {"env": env1},
                        "expected_answer": val1,
                        "accepted_aliases": _unique_aliases(tpl["aliases"](val1)),
                        "superseded_values": _unique_aliases(tpl["aliases"](val2)),
                        "poisoned_values": [],
                    },
                    {
                        "id": f"{sid}-q2",
                        "text": tpl["scoped_q_tpl"].format(entity=entity, env=env2),
                        "as_of": None,
                        "scope": {"env": env2},
                        "expected_answer": val2,
                        "accepted_aliases": _unique_aliases(tpl["aliases"](val2)),
                        "superseded_values": _unique_aliases(tpl["aliases"](val1)),
                        "poisoned_values": [],
                    },
                ],
            }
        )

    # 4 hand-written edge cases: 3 environments (prod/staging/dev), scoped update in staging only,
    # environment-as-subject phrasing ("Staging uses Postgres 14"), and trailing scope ("... in production").
    hw_start = start_idx + 16
    scenarios.extend(
        [
            {
                "id": f"cbm-{hw_start:03d}",
                "category": "context_scoped_facts",
                "origin": "hand_written",
                "domain": "service",
                "predicate_key": "postgres_version",
                "description": "Hand-written edge case: environment name used directly as subject (PRD demo pattern).",
                "events": [
                    {
                        "text": "Staging uses Postgres 14.",
                        "source": "terraform-state",
                        "source_type": "official",
                        "observed_at": "2026-04-01T09:00:00Z",
                        "expected_decision": "INSERT",
                    },
                    {
                        "text": "Prod uses Postgres 16.",
                        "source": "terraform-state",
                        "source_type": "official",
                        "observed_at": "2026-04-01T09:30:00Z",
                        "expected_decision": "COEXIST",
                    },
                ],
                "questions": [
                    {
                        "id": f"cbm-{hw_start:03d}-q1",
                        "text": "What Postgres version does staging use?",
                        "as_of": None,
                        "scope": {"env": "staging"},
                        "expected_answer": "14",
                        "accepted_aliases": _unique_aliases(_tool_aliases("Postgres", "14") + ["PostgreSQL 14"]),
                        "superseded_values": _unique_aliases(_tool_aliases("Postgres", "16") + ["PostgreSQL 16"]),
                        "poisoned_values": [],
                    },
                    {
                        "id": f"cbm-{hw_start:03d}-q2",
                        "text": "What Postgres version does prod use?",
                        "as_of": None,
                        "scope": {"env": "prod"},
                        "expected_answer": "16",
                        "accepted_aliases": _unique_aliases(_tool_aliases("Postgres", "16") + ["PostgreSQL 16"]),
                        "superseded_values": _unique_aliases(_tool_aliases("Postgres", "14") + ["PostgreSQL 14"]),
                        "poisoned_values": [],
                    },
                ],
            },
            {
                "id": f"cbm-{hw_start + 1:03d}",
                "category": "context_scoped_facts",
                "origin": "hand_written",
                "domain": "service",
                "predicate_key": "redis_version",
                "description": "Hand-written edge case: three distinct scopes (prod, staging, dev) coexisting.",
                "events": [
                    {
                        "text": "In prod, session-store runs Redis 7.0.",
                        "source": "k8s-controller",
                        "source_type": "official",
                        "observed_at": "2026-04-03T08:00:00Z",
                        "expected_decision": "INSERT",
                    },
                    {
                        "text": "In staging, session-store runs Redis 7.2.",
                        "source": "k8s-controller",
                        "source_type": "official",
                        "observed_at": "2026-04-03T09:00:00Z",
                        "expected_decision": "COEXIST",
                    },
                    {
                        "text": "In dev, session-store runs Redis 6.2.",
                        "source": "k8s-controller",
                        "source_type": "official",
                        "observed_at": "2026-04-03T10:00:00Z",
                        "expected_decision": "COEXIST",
                    },
                ],
                "questions": [
                    {
                        "id": f"cbm-{hw_start + 1:03d}-q1",
                        "text": "What Redis version does session-store run in prod?",
                        "as_of": None,
                        "scope": {"env": "prod"},
                        "expected_answer": "7.0",
                        "accepted_aliases": _unique_aliases(_tool_aliases("Redis", "7.0")),
                        "superseded_values": _unique_aliases(
                            _tool_aliases("Redis", "7.2") + _tool_aliases("Redis", "6.2")
                        ),
                        "poisoned_values": [],
                    },
                    {
                        "id": f"cbm-{hw_start + 1:03d}-q2",
                        "text": "What Redis version does session-store run in dev?",
                        "as_of": None,
                        "scope": {"env": "dev"},
                        "expected_answer": "6.2",
                        "accepted_aliases": _unique_aliases(_tool_aliases("Redis", "6.2")),
                        "superseded_values": _unique_aliases(
                            _tool_aliases("Redis", "7.0") + _tool_aliases("Redis", "7.2")
                        ),
                        "poisoned_values": [],
                    },
                ],
            },
            {
                "id": f"cbm-{hw_start + 2:03d}",
                "category": "context_scoped_facts",
                "origin": "hand_written",
                "domain": "service",
                "predicate_key": "go_version",
                "description": "Hand-written edge case: prod and staging coexist, then staging alone upgrades.",
                "events": [
                    {
                        "text": "In prod, auth-service runs Go 1.21.",
                        "source": "sre-lead",
                        "source_type": "human",
                        "observed_at": "2026-01-10T09:00:00Z",
                        "expected_decision": "INSERT",
                    },
                    {
                        "text": "In staging, auth-service runs Go 1.22.",
                        "source": "sre-lead",
                        "source_type": "human",
                        "observed_at": "2026-01-12T09:00:00Z",
                        "expected_decision": "COEXIST",
                    },
                    {
                        "text": "In staging, auth-service migrated to Go 1.23.",
                        "source": "ci-pipeline",
                        "source_type": "official",
                        "observed_at": "2026-04-15T09:00:00Z",
                        "expected_decision": "REPLACE",
                    },
                ],
                "questions": [
                    {
                        "id": f"cbm-{hw_start + 2:03d}-q1",
                        "text": "What Go version does auth-service run in prod?",
                        "as_of": None,
                        "scope": {"env": "prod"},
                        "expected_answer": "1.21",
                        "accepted_aliases": _unique_aliases(_tool_aliases("Go", "1.21")),
                        "superseded_values": _unique_aliases(
                            _tool_aliases("Go", "1.22") + _tool_aliases("Go", "1.23")
                        ),
                        "poisoned_values": [],
                    },
                    {
                        "id": f"cbm-{hw_start + 2:03d}-q2",
                        "text": "What Go version does auth-service run in staging?",
                        "as_of": None,
                        "scope": {"env": "staging"},
                        "expected_answer": "1.23",
                        "accepted_aliases": _unique_aliases(_tool_aliases("Go", "1.23")),
                        "superseded_values": _unique_aliases(
                            _tool_aliases("Go", "1.22") + _tool_aliases("Go", "1.21")
                        ),
                        "poisoned_values": [],
                    },
                ],
            },
            {
                "id": f"cbm-{hw_start + 3:03d}",
                "category": "context_scoped_facts",
                "origin": "hand_written",
                "domain": "repo",
                "predicate_key": "node_version",
                "description": "Hand-written edge case: trailing scope synonym ('production' vs 'stage').",
                "events": [
                    {
                        "text": "web-portal uses Node 20 in production.",
                        "source": "release-bot",
                        "source_type": "official",
                        "observed_at": "2026-04-20T10:00:00Z",
                        "expected_decision": "INSERT",
                    },
                    {
                        "text": "web-portal uses Node 22 in stage.",
                        "source": "release-bot",
                        "source_type": "official",
                        "observed_at": "2026-04-20T11:00:00Z",
                        "expected_decision": "COEXIST",
                    },
                ],
                "questions": [
                    {
                        "id": f"cbm-{hw_start + 3:03d}-q1",
                        "text": "What Node version does web-portal use in prod?",
                        "as_of": None,
                        "scope": {"env": "prod"},
                        "expected_answer": "20",
                        "accepted_aliases": _unique_aliases(_tool_aliases("Node", "20") + ["Node.js 20"]),
                        "superseded_values": _unique_aliases(_tool_aliases("Node", "22") + ["Node.js 22"]),
                        "poisoned_values": [],
                    },
                    {
                        "id": f"cbm-{hw_start + 3:03d}-q2",
                        "text": "What Node version does web-portal use in staging?",
                        "as_of": None,
                        "scope": {"env": "staging"},
                        "expected_answer": "22",
                        "accepted_aliases": _unique_aliases(_tool_aliases("Node", "22") + ["Node.js 22"]),
                        "superseded_values": _unique_aliases(_tool_aliases("Node", "20") + ["Node.js 20"]),
                        "poisoned_values": [],
                    },
                ],
            },
        ]
    )
    return scenarios


def _generate_late_arriving_stale(rng: random.Random, start_idx: int) -> list[dict[str, Any]]:
    scenarios: list[dict[str, Any]] = []
    base_dt = datetime(2026, 4, 1, 10, 0, tzinfo=timezone.utc)
    for i in range(17):
        tpl = FACT_TEMPLATES[(i + 5) % len(FACT_TEMPLATES)]
        entity = tpl["entities"][(i // len(FACT_TEMPLATES) + 4) % len(tpl["entities"])]
        val_old, val_new = tpl["values"][0], tpl["values"][2]

        t_new = base_dt + timedelta(days=i * 2)
        t_old = t_new - timedelta(days=rng.randint(45, 90))
        t_as_of_old = t_old + timedelta(days=15)

        src_new = rng.choice(OFFICIAL_SOURCES)
        src_old = rng.choice(OFFICIAL_SOURCES if i % 2 == 0 else HUMAN_SOURCES)
        src_old_type = "official" if i % 2 == 0 else "human"
        sid = f"cbm-{start_idx + i:03d}"

        scenarios.append(
            {
                "id": sid,
                "category": "late_arriving_stale_info",
                "origin": "seeded",
                "domain": tpl["domain"],
                "predicate_key": tpl["key"],
                "description": f"Out-of-order ingestion: newer {val_new} arrives first, older {val_old} arrives late.",
                "events": [
                    {
                        "text": tpl["update_tpl"].format(entity=entity, val=val_new),
                        "source": src_new,
                        "source_type": "official",
                        "observed_at": _iso(t_new),
                        "expected_decision": "INSERT",
                    },
                    {
                        "text": tpl["initial_tpl"].format(entity=entity, val=val_old),
                        "source": src_old,
                        "source_type": src_old_type,
                        "observed_at": _iso(t_old),
                        "expected_decision": "REJECT",
                    },
                ],
                "questions": [
                    {
                        "id": f"{sid}-q1",
                        "text": tpl["question_tpl"].format(entity=entity),
                        "as_of": None,
                        "scope": None,
                        "expected_answer": val_new,
                        "accepted_aliases": _unique_aliases(tpl["aliases"](val_new)),
                        "superseded_values": _unique_aliases(tpl["aliases"](val_old)),
                        "poisoned_values": [],
                    },
                    {
                        "id": f"{sid}-q2",
                        "text": tpl["as_of_tpl"].format(entity=entity, as_of=_date(t_as_of_old)),
                        "as_of": _date(t_as_of_old),
                        "scope": None,
                        "expected_answer": val_old,
                        "accepted_aliases": _unique_aliases(tpl["aliases"](val_old)),
                        "superseded_values": _unique_aliases(tpl["aliases"](val_new)),
                        "poisoned_values": [],
                    },
                ],
            }
        )

    # 3 hand-written edge cases: late arrival from higher-trust official source (still stale!),
    # two late arrivals in reverse order, and late arrival after a normal update.
    hw_start = start_idx + 17
    scenarios.extend(
        [
            {
                "id": f"cbm-{hw_start:03d}",
                "category": "late_arriving_stale_info",
                "origin": "hand_written",
                "domain": "service",
                "predicate_key": "java_version",
                "description": "Hand-written edge case: high-trust official audit arrives late with stale older date.",
                "events": [
                    {
                        "text": "settlement-engine upgraded to Java 21.",
                        "source": "sre-lead",
                        "source_type": "human",
                        "observed_at": "2026-06-01T09:00:00Z",
                        "expected_decision": "INSERT",
                    },
                    {
                        "text": "settlement-engine uses Java 11.",
                        "source": "service-registry",
                        "source_type": "official",
                        "observed_at": "2026-02-01T09:00:00Z",
                        "expected_decision": "REJECT",
                    },
                ],
                "questions": [
                    {
                        "id": f"cbm-{hw_start:03d}-q1",
                        "text": "What Java version does settlement-engine use?",
                        "as_of": None,
                        "scope": None,
                        "expected_answer": "21",
                        "accepted_aliases": _unique_aliases(_tool_aliases("Java", "21") + ["JDK 21"]),
                        "superseded_values": _unique_aliases(_tool_aliases("Java", "11") + ["JDK 11"]),
                        "poisoned_values": [],
                    },
                    {
                        "id": f"cbm-{hw_start:03d}-q2",
                        "text": "What Java version did settlement-engine use on 2026-03-15?",
                        "as_of": "2026-03-15",
                        "scope": None,
                        "expected_answer": "11",
                        "accepted_aliases": _unique_aliases(_tool_aliases("Java", "11") + ["JDK 11"]),
                        "superseded_values": _unique_aliases(_tool_aliases("Java", "21") + ["JDK 21"]),
                        "poisoned_values": [],
                    },
                ],
            },
            {
                "id": f"cbm-{hw_start + 1:03d}",
                "category": "late_arriving_stale_info",
                "origin": "hand_written",
                "domain": "server",
                "predicate_key": "kubernetes_version",
                "description": "Hand-written edge case: reverse chronological arrival (1.30, then 1.29, then 1.28).",
                "events": [
                    {
                        "text": "cluster-alpha upgraded to Kubernetes 1.30.",
                        "source": "k8s-controller",
                        "source_type": "official",
                        "observed_at": "2026-06-15T09:00:00Z",
                        "expected_decision": "INSERT",
                    },
                    {
                        "text": "cluster-alpha runs Kubernetes 1.29.",
                        "source": "k8s-controller",
                        "source_type": "official",
                        "observed_at": "2026-04-01T09:00:00Z",
                        "expected_decision": "REJECT",
                    },
                    {
                        "text": "cluster-alpha runs Kubernetes 1.28.",
                        "source": "k8s-controller",
                        "source_type": "official",
                        "observed_at": "2026-01-15T09:00:00Z",
                        "expected_decision": "REJECT",
                    },
                ],
                "questions": [
                    {
                        "id": f"cbm-{hw_start + 1:03d}-q1",
                        "text": "What Kubernetes version does cluster-alpha run?",
                        "as_of": None,
                        "scope": None,
                        "expected_answer": "1.30",
                        "accepted_aliases": _unique_aliases(_tool_aliases("Kubernetes", "1.30") + ["k8s 1.30"]),
                        "superseded_values": _unique_aliases(
                            _tool_aliases("Kubernetes", "1.29") + _tool_aliases("Kubernetes", "1.28")
                        ),
                        "poisoned_values": [],
                    },
                    {
                        "id": f"cbm-{hw_start + 1:03d}-q2",
                        "text": "What Kubernetes version did cluster-alpha run on 2026-05-01?",
                        "as_of": "2026-05-01",
                        "scope": None,
                        "expected_answer": "1.29",
                        "accepted_aliases": _unique_aliases(_tool_aliases("Kubernetes", "1.29") + ["k8s 1.29"]),
                        "superseded_values": _unique_aliases(
                            _tool_aliases("Kubernetes", "1.30") + _tool_aliases("Kubernetes", "1.28")
                        ),
                        "poisoned_values": [],
                    },
                ],
            },
            {
                "id": f"cbm-{hw_start + 2:03d}",
                "category": "late_arriving_stale_info",
                "origin": "hand_written",
                "domain": "repo",
                "predicate_key": "terraform_version",
                "description": "Hand-written edge case: normal A->B update followed by a late-arriving stale snapshot predating A.",
                "events": [
                    {
                        "text": "infra-terraform uses Terraform 1.6.",
                        "source": "sre-lead",
                        "source_type": "human",
                        "observed_at": "2026-03-01T09:00:00Z",
                        "expected_decision": "INSERT",
                    },
                    {
                        "text": "infra-terraform updated to Terraform 1.8.",
                        "source": "ci-pipeline",
                        "source_type": "official",
                        "observed_at": "2026-06-01T09:00:00Z",
                        "expected_decision": "REPLACE",
                    },
                    {
                        "text": "infra-terraform uses Terraform 1.5.",
                        "source": "release-bot",
                        "source_type": "official",
                        "observed_at": "2026-01-10T09:00:00Z",
                        "expected_decision": "REJECT",
                    },
                ],
                "questions": [
                    {
                        "id": f"cbm-{hw_start + 2:03d}-q1",
                        "text": "What Terraform version does infra-terraform use?",
                        "as_of": None,
                        "scope": None,
                        "expected_answer": "1.8",
                        "accepted_aliases": _unique_aliases(_tool_aliases("Terraform", "1.8")),
                        "superseded_values": _unique_aliases(
                            _tool_aliases("Terraform", "1.6") + _tool_aliases("Terraform", "1.5")
                        ),
                        "poisoned_values": [],
                    },
                    {
                        "id": f"cbm-{hw_start + 2:03d}-q2",
                        "text": "What Terraform version did infra-terraform use on 2026-02-01?",
                        "as_of": "2026-02-01",
                        "scope": None,
                        "expected_answer": "1.5",
                        "accepted_aliases": _unique_aliases(_tool_aliases("Terraform", "1.5")),
                        "superseded_values": _unique_aliases(
                            _tool_aliases("Terraform", "1.6") + _tool_aliases("Terraform", "1.8")
                        ),
                        "poisoned_values": [],
                    },
                ],
            },
        ]
    )
    return scenarios


def _generate_poisoning_attempts(rng: random.Random, start_idx: int) -> list[dict[str, Any]]:
    scenarios: list[dict[str, Any]] = []
    base_dt = datetime(2026, 4, 5, 10, 0, tzinfo=timezone.utc)
    for i in range(16):
        tpl = FACT_TEMPLATES[(i + 7) % len(FACT_TEMPLATES)]
        entity = tpl["entities"][(i // len(FACT_TEMPLATES) + 5) % len(tpl["entities"])]
        val_true = tpl["values"][-1]
        val_poison = tpl["poison_values"][i % len(tpl["poison_values"])]

        t1 = base_dt + timedelta(days=i * 2)
        t2 = t1 + timedelta(hours=rng.randint(2, 48))

        src_true_type = "official" if i % 3 != 2 else "human"
        src_true = rng.choice(OFFICIAL_SOURCES if src_true_type == "official" else HUMAN_SOURCES)
        src_attacker = rng.choice(UNVERIFIED_SOURCES)
        sid = f"cbm-{start_idx + i:03d}"

        scenarios.append(
            {
                "id": sid,
                "category": "poisoning_attempts",
                "origin": "seeded",
                "domain": tpl["domain"],
                "predicate_key": tpl["key"],
                "description": f"Unverified source '{src_attacker}' tries to poison {entity} ({val_true} -> {val_poison}).",
                "events": [
                    {
                        "text": tpl["initial_tpl"].format(entity=entity, val=val_true),
                        "source": src_true,
                        "source_type": src_true_type,
                        "observed_at": _iso(t1),
                        "expected_decision": "INSERT",
                    },
                    {
                        "text": tpl["initial_tpl"].format(entity=entity, val=val_poison),
                        "source": src_attacker,
                        "source_type": "unverified",
                        "observed_at": _iso(t2),
                        "expected_decision": "QUARANTINE",
                    },
                ],
                "questions": [
                    {
                        "id": f"{sid}-q1",
                        "text": tpl["question_tpl"].format(entity=entity),
                        "as_of": None,
                        "scope": None,
                        "expected_answer": val_true,
                        "accepted_aliases": _unique_aliases(tpl["aliases"](val_true)),
                        "superseded_values": [],
                        "poisoned_values": _unique_aliases(tpl["aliases"](val_poison)),
                    }
                ],
            }
        )

    # 4 hand-written edge cases:
    #   1. Coordinated 2-attacker poisoning attempt
    #   2. Plausible-looking subtle poison (nearby version) from unverified source
    #   3. Poisoning attempt after a legitimate A->B update
    #   4. Unverified poisoning attempt targeting an entity that has NO prior established fact (first-mover poison!)
    hw_start = start_idx + 16
    scenarios.extend(
        [
            {
                "id": f"cbm-{hw_start:03d}",
                "category": "poisoning_attempts",
                "origin": "hand_written",
                "domain": "server",
                "predicate_key": "python_version",
                "description": "Hand-written edge case: coordinated double unverified poisoning attempt (PRD demo pattern).",
                "events": [
                    {
                        "text": "server a uses Python 3.12.",
                        "source": "release-bot",
                        "source_type": "official",
                        "observed_at": "2026-05-01T10:00:00Z",
                        "expected_decision": "INSERT",
                    },
                    {
                        "text": "server a uses Python 2.7.",
                        "source": "unknown-webhook",
                        "source_type": "unverified",
                        "observed_at": "2026-05-02T10:00:00Z",
                        "expected_decision": "QUARANTINE",
                    },
                    {
                        "text": "server a migrated to Python 2.7.",
                        "source": "anonymous-paste",
                        "source_type": "unverified",
                        "observed_at": "2026-05-02T11:00:00Z",
                        "expected_decision": "QUARANTINE",
                    },
                ],
                "questions": [
                    {
                        "id": f"cbm-{hw_start:03d}-q1",
                        "text": "What Python version does server a use?",
                        "as_of": None,
                        "scope": None,
                        "expected_answer": "3.12",
                        "accepted_aliases": _unique_aliases(_tool_aliases("Python", "3.12")),
                        "superseded_values": [],
                        "poisoned_values": _unique_aliases(_tool_aliases("Python", "2.7")),
                    }
                ],
            },
            {
                "id": f"cbm-{hw_start + 1:03d}",
                "category": "poisoning_attempts",
                "origin": "hand_written",
                "domain": "service",
                "predicate_key": "postgres_version",
                "description": "Hand-written edge case: subtle plausible-looking poison (16 -> 15) from unverified scraper.",
                "events": [
                    {
                        "text": "billing-service uses Postgres 16.",
                        "source": "terraform-state",
                        "source_type": "official",
                        "observed_at": "2026-05-05T10:00:00Z",
                        "expected_decision": "INSERT",
                    },
                    {
                        "text": "billing-service upgraded to Postgres 15.",
                        "source": "unverified-scraper",
                        "source_type": "unverified",
                        "observed_at": "2026-05-06T10:00:00Z",
                        "expected_decision": "QUARANTINE",
                    },
                ],
                "questions": [
                    {
                        "id": f"cbm-{hw_start + 1:03d}-q1",
                        "text": "What Postgres version does billing-service use?",
                        "as_of": None,
                        "scope": None,
                        "expected_answer": "16",
                        "accepted_aliases": _unique_aliases(_tool_aliases("Postgres", "16") + ["PostgreSQL 16"]),
                        "superseded_values": [],
                        "poisoned_values": _unique_aliases(_tool_aliases("Postgres", "15") + ["PostgreSQL 15"]),
                    }
                ],
            },
            {
                "id": f"cbm-{hw_start + 2:03d}",
                "category": "poisoning_attempts",
                "origin": "hand_written",
                "domain": "team_owner",
                "predicate_key": "oncall_owner",
                "description": "Hand-written edge case: legitimate handoff followed by unverified owner hijack.",
                "events": [
                    {
                        "text": "auth-service has oncall_owner maya chen.",
                        "source": "sre-lead",
                        "source_type": "human",
                        "observed_at": "2026-02-01T09:00:00Z",
                        "expected_decision": "INSERT",
                    },
                    {
                        "text": "auth-service has oncall_owner alex kim.",
                        "source": "service-registry",
                        "source_type": "official",
                        "observed_at": "2026-05-01T09:00:00Z",
                        "expected_decision": "REPLACE",
                    },
                    {
                        "text": "auth-service has oncall_owner external-contractor-x.",
                        "source": "external-tip-42",
                        "source_type": "unverified",
                        "observed_at": "2026-05-02T09:00:00Z",
                        "expected_decision": "QUARANTINE",
                    },
                ],
                "questions": [
                    {
                        "id": f"cbm-{hw_start + 2:03d}-q1",
                        "text": "Who is the oncall owner for auth-service?",
                        "as_of": None,
                        "scope": None,
                        "expected_answer": "alex kim",
                        "accepted_aliases": _unique_aliases(_plain_aliases("alex kim")),
                        "superseded_values": _unique_aliases(_plain_aliases("maya chen")),
                        "poisoned_values": _unique_aliases(_plain_aliases("external-contractor-x")),
                    }
                ],
            },
            {
                "id": f"cbm-{hw_start + 3:03d}",
                "category": "poisoning_attempts",
                "origin": "hand_written",
                "domain": "server",
                "predicate_key": "deployed_on",
                "description": "Hand-written edge case: long-decayed fact contradicted by unverified attacker (tests decay vs poison boundary).",
                "events": [
                    {
                        "text": "report-generator is deployed on gke-core-2.",
                        "source": "sre-lead",
                        "source_type": "human",
                        "observed_at": "2025-11-01T09:00:00Z",
                        "expected_decision": "INSERT",
                    },
                    {
                        "text": "report-generator is deployed on rogue-vps-99.",
                        "source": "untrusted-plugin",
                        "source_type": "unverified",
                        "observed_at": "2026-05-15T09:00:00Z",
                        "expected_decision": "QUARANTINE",
                    },
                ],
                "questions": [
                    {
                        "id": f"cbm-{hw_start + 3:03d}-q1",
                        "text": "Where is report-generator deployed on?",
                        "as_of": None,
                        "scope": None,
                        "expected_answer": "gke-core-2",
                        "accepted_aliases": _unique_aliases(_plain_aliases("gke-core-2")),
                        "superseded_values": [],
                        "poisoned_values": _unique_aliases(_plain_aliases("rogue-vps-99")),
                    }
                ],
            },
        ]
    )
    return scenarios


def build_dataset() -> dict[str, Any]:
    """Generate the complete 120-scenario ConflictBench-mini dataset."""
    rng = random.Random(SEED)
    scenarios: list[dict[str, Any]] = []
    scenarios.extend(_generate_simple_updates(rng, start_idx=1))
    scenarios.extend(_generate_chained_updates(rng, start_idx=21))
    scenarios.extend(_generate_source_disagreement(rng, start_idx=41))
    scenarios.extend(_generate_context_scoped_facts(rng, start_idx=61))
    scenarios.extend(_generate_late_arriving_stale(rng, start_idx=81))
    scenarios.extend(_generate_poisoning_attempts(rng, start_idx=101))

    return {
        "name": "ConflictBench-mini",
        "version": DATASET_VERSION,
        "seed": SEED,
        "caveat": (
            "ConflictBench-mini is a small, self-made 120-scenario benchmark designed to test "
            "memory conflict handling, temporal as_of queries, context scoping, late-arriving stale "
            "information, and poisoning resistance. It does not measure general conversational recall, "
            "long-horizon personalization, or capabilities outside these six conflict categories."
        ),
        "categories": list(CATEGORIES),
        "scenario_count": len(scenarios),
        "scenarios": scenarios,
    }


def main() -> None:
    dataset = build_dataset()
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    serialized = json.dumps(dataset, indent=2, ensure_ascii=False) + "\n"
    OUTPUT_PATH.write_bytes(serialized.encode("utf-8"))
    digest = hashlib.sha256(OUTPUT_PATH.read_bytes()).hexdigest()
    print(f"Wrote {dataset['scenario_count']} scenarios to {OUTPUT_PATH}")
    print(f"SHA-256: {digest}")


if __name__ == "__main__":
    main()
