"""Fetch ERROR/WARN log lines from Elasticsearch (methodology: 5 min window, 2000 chars)."""
from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any

import httpx

ES_URL = os.getenv("ELASTICSEARCH_URL", "http://localhost:9200")
INDEX_PATTERN = os.getenv("ES_LOG_INDEX", "logs-*")


def _build_query(services_glob: str, minutes: int) -> dict[str, Any]:
    return {
        "size": 500,
        "query": {
            "bool": {
                "must": [
                    {"range": {"@timestamp": {"gte": f"now-{minutes}m", "lte": "now/m"}}},
                    {
                        "bool": {
                            "should": [
                                {"term": {"level.keyword": "ERROR"}},
                                {"term": {"log.level": "ERROR"}},
                                {"term": {"level": "ERROR"}},
                                {"term": {"level.keyword": "WARN"}},
                                {"term": {"log.level": "WARN"}},
                                {"term": {"level": "WARN"}},
                            ],
                            "minimum_should_match": 1,
                        }
                    },
                ],
            }
        },
        "sort": [{"@timestamp": "desc"}],
    }


def fetch_log_lines(
    minutes: int = 5, es_url: str | None = None, index: str | None = None, client: httpx.Client | None = None
) -> list[str]:
    base = (es_url or ES_URL).rstrip("/")
    idx = index or INDEX_PATTERN
    use = client or httpx.Client(timeout=20.0)
    own = client is None
    try:
        q = _build_query("*", minutes)
        r = use.post(f"{base}/{idx}/_search", json=q, headers={"Content-Type": "application/json"})
        if r.status_code >= 400:
            return []
        hits = r.json().get("hits", {}).get("hits", [])
        out: list[str] = []
        for h in hits:
            src = h.get("_source", {})
            msg = src.get("message") or src.get("log", {}).get("message") or str(src)[:2000]
            out.append(str(msg)[:2000])
        return out
    except Exception:
        return []
    finally:
        if own:
            use.close()
