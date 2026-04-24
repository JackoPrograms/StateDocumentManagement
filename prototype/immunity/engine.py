from __future__ import annotations

import os
import time
from datetime import UTC, datetime, timedelta

import httpx
import numpy as np

from immunity.config import ImmunityConfig
from immunity.es_client import fetch_log_lines
from immunity.jaeger_client import fetch_span_lines
from immunity.pipeline import Invariants, SemanticImmunityPipeline, StateVector
from immunity.prom_client import fetch_p_vector
from immunity.rag import build_rag_context, call_llm_rag
from immunity.reaction import execute_action

DOC_URL = os.getenv("DOC_URL", "http://doc-service:8002")
POLL_SECONDS = int(os.getenv("IMMUNITY_POLL_SECONDS", "60"))
PROMETHEUS_URL = os.getenv("PROMETHEUS_URL", "http://localhost:9090")
USE_PROMETHEUS = os.getenv("USE_PROMETHEUS", "1") == "1"
FALLBACK_SNAPSHOT = os.getenv("FALLBACK_METRICS_SNAPSHOT", "1") == "1"


def _p_from_doc_snapshot(client: httpx.Client) -> dict[str, float]:
    r = client.get(f"{DOC_URL}/internal/metrics-snapshot", timeout=15).json()
    return {
        "p1": float(r.get("p1_rps", 0)),
        "p2": float(r.get("p2_latency_p95", 0)),
        "p3": float(r.get("p3_replicas", 2)),
        "p4": float(r.get("p4_error_ratio", 0)),
        "p5": float(r.get("p5_cpu_cores", 0)),
        "p6": float(r.get("p6_memory_bytes", 0)),
        "p7": float(r.get("p7_queue_depth", 0)),
        "p8": float(r.get("p8_db_connections", 0)),
    }


def fetch_p_state(client: httpx.Client) -> StateVector:
    if USE_PROMETHEUS:
        try:
            p = fetch_p_vector(PROMETHEUS_URL, client=client)
            if p.get("p1", 0) or p.get("p2", 0) or p.get("p3", 0):
                return _vector_from_p(p)
        except Exception:
            pass
    if FALLBACK_SNAPSHOT:
        p = _p_from_doc_snapshot(client)
        return _vector_from_p(p)
    raise RuntimeError("No P(t) source")


def _vector_from_p(p: dict[str, float]) -> StateVector:
    return StateVector(
        timestamp=datetime.now(UTC),
        p1_rps=p.get("p1", 0.0),
        p2_latency_p95=p.get("p2", 0.0),
        p3_replicas=max(1.0, p.get("p3", 1.0)),
        p4_error_ratio=p.get("p4", 0.0),
        p5_cpu_cores=p.get("p5", 0.0),
        p6_memory_bytes=p.get("p6", 0.0),
        p7_queue_depth=p.get("p7", 0.0),
        p8_db_connections=p.get("p8", 0.0),
    )


def fetch_semantic_texts(client: httpx.Client) -> list[str]:
    es_lines = fetch_log_lines(minutes=5, client=client)
    j_lines = fetch_span_lines(lookback_minutes=5, client=client)
    if not es_lines and not j_lines:
        r = client.get(f"{DOC_URL}/internal/recent-events", timeout=10)
        ev = r.json().get("events", [])
        return list(ev) if ev else [""]
    return [x for x in (es_lines + j_lines) if x]


def bootstrap_training(pipeline: SemanticImmunityPipeline) -> None:
    now = datetime.now(UTC)
    history: list[Invariants] = []
    semantic: list[np.ndarray] = []
    for i in range(90):
        state = StateVector(
            timestamp=now - timedelta(minutes=90 - i),
            p1_rps=35.0 + (i % 12) * 0.5,
            p2_latency_p95=0.22 + (i % 6) * 0.02,
            p3_replicas=2.0 + (i % 2),
            p4_error_ratio=0.002 + (i % 5) * 0.0008,
            p5_cpu_cores=1.2 + (i % 5) * 0.1,
            p6_memory_bytes=800_000_000 + (i % 7) * 10_000_000,
            p7_queue_depth=5.0 + (i % 4) * 1.5,
            p8_db_connections=4.0 + (i % 3),
        )
        history.append(pipeline.compute_invariants(state))
        semantic.append(
            pipeline.encode_semantic_state(
                [
                    "INFO normal operation doc-service",
                    "INFO queue stable",
                    "WARN transient retry external-adapter",
                ]
            )
        )
    pipeline.train_tubes_iqr(history, use_iqr=True)
    pipeline.train_semantic_reference(semantic)


def run() -> None:
    cfg = ImmunityConfig()
    pipeline = SemanticImmunityPipeline(cfg)
    bootstrap_training(pipeline)
    with httpx.Client(timeout=20.0) as client:
        while True:
            try:
                state = fetch_p_state(client)
                texts = fetch_semantic_texts(client)
                log_excerpt = " | ".join(texts)[:4_000]
                inv = pipeline.compute_invariants(state)
                vector = pipeline.encode_semantic_state(texts if texts else [""])
                detection = pipeline.detect_hybrid(inv, vector)
                if detection["incident"]:
                    similar = pipeline.search_similar(vector, limit=5)
                    action_heur = pipeline.recommend_action(detection)
                    ctx = build_rag_context(detection, log_excerpt, similar)
                    llm = call_llm_rag(ctx)
                    action = str(llm.get("action", action_heur))
                    if action not in ("restart_pod", "scale_up", "isolation"):
                        action = action_heur
                    pipeline.store_incident(vector, detection, log_excerpt, action)
                    if os.getenv("EXECUTE_K8S_REACTION", "0") == "1":
                        try:
                            ex = execute_action(action)
                            print("INCIDENT", action, "k8s:", ex, "llm", llm.get("cause", ""), flush=True)
                        except Exception as exk:  # pragma: no cover
                            print("INCIDENT", action, "k8s failed:", exk, "llm", llm, flush=True)
                    else:
                        print("INCIDENT", action, "llm", llm, flush=True)
                else:
                    print("NORMAL", inv.as_dict(), flush=True)
            except Exception as exc:
                print("engine error:", str(exc), flush=True)
            time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    run()
