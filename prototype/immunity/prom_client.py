from __future__ import annotations

import os
import time
from typing import Any

import httpx

from immunity.promql import PROMQL


def _parse_scalar(data: dict[str, Any]) -> float:
    r = data.get("data", {}).get("result", [])
    if not r:
        return 0.0
    v = r[0].get("value", [None, "0"])[1]
    if v == "NaN" or v is None:
        return 0.0
    return float(v)


def query_instant(
    base_url: str, query: str, at: float | None = None, client: httpx.Client | None = None
) -> float:
    params: dict[str, str] = {"query": query}
    if at is not None:
        params["time"] = str(at)
    use_client = client or httpx.Client(timeout=30.0)
    own = client is None
    try:
        r = use_client.get(f"{base_url.rstrip('/')}/api/v1/query", params=params)
        r.raise_for_status()
        return _parse_scalar(r.json())
    finally:
        if own:
            use_client.close()


def query_range(
    base_url: str, query: str, start: float, end: float, step: str = "60s", client: httpx.Client | None = None
) -> list[tuple[float, float]]:
    """Return list of (timestamp, value) for range query."""
    params = {"query": query, "start": str(start), "end": str(end), "step": step}
    use_client = client or httpx.Client(timeout=60.0)
    own = client is None
    try:
        r = use_client.get(f"{base_url.rstrip('/')}/api/v1/query_range", params=params)
        r.raise_for_status()
        j = r.json()
        rlist = j.get("data", {}).get("result", [])
        if not rlist or not rlist[0].get("values"):
            return []
        out: list[tuple[float, float]] = []
        for ts, v in rlist[0]["values"]:
            try:
                out.append((float(ts), float(v)))
            except (TypeError, ValueError):
                pass
        return out
    finally:
        if own:
            use_client.close()


def fetch_p_vector(
    prometheus_url: str | None = None, at: float | None = None, client: httpx.Client | None = None
) -> dict[str, float]:
    base = prometheus_url or os.getenv("PROMETHEUS_URL", "http://localhost:9090")
    t = at if at is not None else time.time()
    out: dict[str, float] = {}
    for k, q in PROMQL.items():
        try:
            out[k] = query_instant(base, q, at=t, client=client)
        except Exception:
            out[k] = 0.0
    return out


def range_timestamps_30d(step_sec: int = 60) -> tuple[float, float, str]:
    end = time.time()
    start = end - 30 * 24 * 3600
    return start, end, f"{step_sec}s"
