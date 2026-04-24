"""
Build invariant tubes from Prometheus range queries (methodology: 30d, 1m step - use shorter for demo).
Run: python -m immunity.train_prometheus_history
"""
from __future__ import annotations

import os
import time
from datetime import UTC, datetime

import httpx

from immunity.pipeline import Invariants, SemanticImmunityPipeline, StateVector
from immunity.prom_client import query_range
from immunity.promql import PROMQL
from immunity.training import tubes_from_history

PROM = os.getenv("PROMETHEUS_URL", "http://localhost:9090")
DAYS = int(os.getenv("TRAIN_DAYS", "7"))


def _aligned_series(
    prom_url: str, query: str, start: float, end: float, client: httpx.Client
) -> list[tuple[float, float]]:
    return query_range(prom_url, query, start, end, "60s", client=client)


def main() -> None:
    end = time.time()
    start = end - DAYS * 24 * 3600
    with httpx.Client(timeout=60.0) as client:
        series: dict[str, list[tuple[float, float]]] = {}
        for k, q in PROMQL.items():
            series[k] = _aligned_series(PROM, q, start, end, client)
    # align by min length
    lens = [len(v) for v in series.values() if v]
    if not lens:
        print("no data from Prometheus; using synthetic bootstrap only")
        return
    m = min(lens)
    history: list[Invariants] = []
    pipe = SemanticImmunityPipeline()
    for i in range(m):
        p = {k: series[k][i][1] for k in series if i < len(series[k])}
        if len(p) < 8:
            continue
        st = StateVector(
            timestamp=datetime.fromtimestamp(series["p1"][i][0], tz=UTC),
            p1_rps=p.get("p1", 0),
            p2_latency_p95=p.get("p2", 0),
            p3_replicas=max(1.0, p.get("p3", 1)),
            p4_error_ratio=p.get("p4", 0),
            p5_cpu_cores=p.get("p5", 0),
            p6_memory_bytes=p.get("p6", 0),
            p7_queue_depth=p.get("p7", 0),
            p8_db_connections=p.get("p8", 0),
        )
        history.append(pipe.compute_invariants(st))
    t = tubes_from_history(history, use_iqr=True)
    print("Tubes:", t)


if __name__ == "__main__":
    import sys

    try:
        main()
    except Exception as e:  # pragma: no cover
        print("train_prometheus_history error:", e, file=sys.stderr)
        sys.exit(1)
