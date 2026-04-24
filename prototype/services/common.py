from __future__ import annotations

import json
import os
from collections import defaultdict, deque
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import redis

FILES_DIR = Path(os.getenv("DOC_FILES_DIR", "/data/files"))
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
JWT_SECRET = os.getenv("JWT_SECRET", "dev-secret")
_MEM_KV: dict[str, str] = {}
_MEM_LISTS: dict[str, deque[str]] = defaultdict(deque)


class LocalRedis:
    def lpush(self, key: str, value: str) -> int:
        _MEM_LISTS[key].appendleft(value)
        return len(_MEM_LISTS[key])

    def ltrim(self, key: str, start: int, end: int) -> None:
        lst = list(_MEM_LISTS[key])[start : end + 1]
        _MEM_LISTS[key] = deque(lst)

    def lrange(self, key: str, start: int, end: int) -> list[str]:
        src = list(_MEM_LISTS[key])
        if end < 0:
            end = len(src) + end
        return src[start : end + 1]

    def llen(self, key: str) -> int:
        return len(_MEM_LISTS[key])

    def get(self, key: str) -> str | None:
        return _MEM_KV.get(key)

    def set(self, key: str, value: str) -> None:
        _MEM_KV[key] = value

    def brpop(self, key: str, timeout: int = 5) -> tuple[str, str] | None:
        if _MEM_LISTS[key]:
            return key, _MEM_LISTS[key].pop()
        return None


def now_iso() -> str:
    return datetime.now(UTC).isoformat()


def get_redis() -> redis.Redis:
    try:
        client = redis.from_url(REDIS_URL, decode_responses=True)
        client.ping()
        return client
    except Exception:
        return LocalRedis()  # type: ignore[return-value]


def ensure_storage() -> None:
    FILES_DIR.mkdir(parents=True, exist_ok=True)
    from services.database import init_db

    init_db()


def push_event(event: dict[str, Any]) -> None:
    r = get_redis()
    r.lpush("events:recent", json.dumps(event))
    r.ltrim("events:recent", 0, 500)
