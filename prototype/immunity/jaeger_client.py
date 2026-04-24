"""Build span description strings from Jaeger query API (error or duration > p95 of window)."""
from __future__ import annotations

import os
from typing import Any

import httpx

JAEGER_QUERY = os.getenv("JAEGER_QUERY_URL", "http://localhost:16686")
SERVICE = "doc-service"


def _parse_duration_us(span: dict[str, Any]) -> float:
    d = span.get("duration", 0)
    return float(d) / 1_000_000.0  # Jaeger returns microseconds


def fetch_span_lines(
    service: str | None = None,
    lookback_minutes: int = 5,
    jaeger_url: str | None = None,
    client: httpx.Client | None = None,
) -> list[str]:
    use = client or httpx.Client(timeout=25.0)
    own = client is None
    base = (jaeger_url or JAEGER_QUERY).rstrip("/")
    svc = service or SERVICE
    try:
        end = int(__import__("time").time() * 1_000_000)
        start = end - lookback_minutes * 60 * 1_000_000
        r = use.get(
            f"{base}/api/traces",
            params={"service": svc, "start": str(start), "end": str(end), "limit": 100},
        )
        if r.status_code >= 400:
            return []
        traces = r.json().get("data", []) or []
        durations: list[float] = []
        spans_meta: list[tuple[dict, float, str, str, bool]] = []
        for tr in traces:
            for sp in tr.get("spans", []):
                dsec = _parse_duration_us(sp)
                durations.append(dsec)
                op = sp.get("operationName", "")
                sc = 0
                for tag in sp.get("tags", []):
                    if tag.get("key") == "error" and str(tag.get("value")).lower() == "true":
                        sc = 2
                    if tag.get("key") == "http.status_code":
                        try:
                            sc = int(tag.get("value", 0))
                        except (TypeError, ValueError):
                            sc = 0
                is_err = sc >= 400 or (sp.get("tags") and any(
                    t.get("key") == "error" for t in sp.get("tags", [])
                ))
                spans_meta.append((sp, dsec, sp.get("process", {}).get("serviceName", svc), op, is_err))
        import numpy as np

        p95 = float(np.percentile(durations, 95)) if len(durations) > 1 else 0.0
        out: list[str] = []
        for _sp, dsec, sname, op, is_err in spans_meta:
            if is_err or (p95 > 0 and dsec > p95):
                err = "true" if is_err else "false"
                out.append(
                    f"service: {sname} operation: {op} duration: {dsec:.3f}s error: {err}"
                )
        return out[:200]
    except Exception:
        return []
    finally:
        if own:
            use.close()
