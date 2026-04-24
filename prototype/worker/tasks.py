from __future__ import annotations

import json
import os
import time
from datetime import UTC, datetime

from celery_app import app
from services.common import get_redis, push_event
from services.database import update_document_status

_DOC_URL = os.getenv("DOC_URL", "http://doc-service:8002")


@app.task(name="worker.tasks.notify_document_processed", queue="doc:processed", bind=True)
def notify_document_processed(self, doc_id: str, payload: dict) -> dict:
    """Notification path per methodology: queue doc:processed."""
    push_event(
        {
            "ts": datetime.now(UTC).isoformat(),
            "level": "INFO",
            "service": "notification-service",
            "message": f"notified for doc_id={doc_id}",
        }
    )
    return {"ok": True, "doc_id": doc_id, "payload": payload}


@app.task(name="worker.tasks.process_document", queue="doc:processing", bind=True, max_retries=3)
def process_document(self, doc_id: str, owner: str, filename: str) -> dict:
    push_event(
        {
            "ts": datetime.now(UTC).isoformat(),
            "level": "INFO",
            "service": "processing-worker",
            "message": f"start processing doc_id={doc_id}",
        }
    )
    time.sleep(1.5)
    ok = update_document_status(doc_id, "processed")
    if not ok:
        import httpx

        with httpx.Client(timeout=10) as client:
            client.post(f"{_DOC_URL}/internal/documents/{doc_id}/status", params={"status": "processed"})

    result = {
        "doc_id": doc_id,
        "owner": owner,
        "filename": filename,
        "status": "processed",
        "processed_at": datetime.now(UTC).isoformat(),
    }
    r = get_redis()
    r.lpush("doc:processed", json.dumps(result))
    r.lpush(
        "notifications",
        json.dumps({"channel": "email", "text": f"Document {doc_id} processed"}),
    )
    push_event(
        {
            "ts": datetime.now(UTC).isoformat(),
            "level": "INFO",
            "service": "processing-worker",
            "message": f"finished processing doc_id={doc_id}",
        }
    )
    notify_document_processed.delay(doc_id, result)
    return result
