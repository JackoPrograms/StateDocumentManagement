import json

from fastapi import FastAPI

from services.common import get_redis
from services.instrumentation import setup_instrumentation

app = FastAPI(title="notification-service")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "notification-service"}


@app.get("/notifications/pending")
def pending(limit: int = 20) -> dict[str, list[dict]]:
    raw = get_redis().lrange("notifications", 0, max(0, limit - 1))
    data = []
    for item in raw:
        try:
            data.append(json.loads(item))
        except json.JSONDecodeError:
            data.append({"raw": item})
    return {"items": data}


setup_instrumentation(app, "notification-service")
