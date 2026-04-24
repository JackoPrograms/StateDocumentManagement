from __future__ import annotations

import json
import os
import re
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import httpx
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from pydantic import BaseModel

from services.common import (
    FILES_DIR,
    ensure_storage,
    get_redis,
    push_event,
)
from services.database import get_document, insert_document, pg_stat_numbackends, update_document_status
from services.instrumentation import setup_instrumentation

app = FastAPI(title="doc-service")
SERVICE_NAME = "doc-service"

CELERY_EXPORTER_URL = os.getenv("CELERY_EXPORTER_URL", "http://celery-exporter:9808/metrics")


class DocumentRecord(BaseModel):
    doc_id: str
    filename: str
    owner: str
    created_at: str
    status: str


def _celery_queue_length(queue_name: str) -> float | None:
    try:
        with httpx.Client(timeout=2) as client:
            text = client.get(CELERY_EXPORTER_URL).text
    except Exception:
        return None
    for line in text.splitlines():
        if line.startswith("#") or not line.strip():
            continue
        m = re.match(
            r'celery_queue_length\{(.+)\}\s+([0-9.eE+-]+)',
            line,
        )
        if not m:
            continue
        labels, val = m.group(1), float(m.group(2))
        if f'queue="{queue_name}"' in labels or f"queue='{queue_name}'" in labels:
            return val
    return None


@app.on_event("startup")
def startup() -> None:
    ensure_storage()


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": SERVICE_NAME}


@app.post("/documents/upload", response_model=DocumentRecord)
async def upload_document(owner: str = Form(...), file: UploadFile = File(...)) -> DocumentRecord:
    from celery_app import app as celery_app_instance

    doc_id = str(uuid4())
    filepath = FILES_DIR / f"{doc_id}_{file.filename}"
    content = await file.read()
    filepath.write_bytes(content)
    insert_document(doc_id=doc_id, owner=owner, filename=file.filename, filepath=str(filepath))

    event = {
        "ts": datetime.now(UTC).isoformat(),
        "level": "INFO",
        "service": SERVICE_NAME,
        "message": f"document uploaded doc_id={doc_id}",
    }
    push_event(event)

    celery_app_instance.send_task(
        "worker.tasks.process_document",
        args=[doc_id, owner, file.filename],
        queue="doc:processing",
    )
    row = get_document(doc_id)
    if not row:
        raise HTTPException(status_code=500, detail="Failed to persist document")
    return DocumentRecord(
        doc_id=doc_id,
        filename=file.filename,
        owner=owner,
        created_at=row["created_at"],
        status="queued_for_processing",
    )


@app.get("/documents/{doc_id}")
def fetch_document(doc_id: str) -> dict[str, Any]:
    row = get_document(doc_id)
    if not row:
        raise HTTPException(status_code=404, detail="Document not found")
    return row


@app.post("/internal/documents/{doc_id}/status")
def set_status(doc_id: str, status: str) -> dict[str, Any]:
    ok = update_document_status(doc_id, status)
    if not ok:
        raise HTTPException(status_code=404, detail="Document not found")
    push_event(
        {
            "ts": datetime.now(UTC).isoformat(),
            "level": "INFO",
            "service": SERVICE_NAME,
            "message": f"status update doc_id={doc_id} status={status}",
        }
    )
    return {"updated": True}


@app.get("/internal/metrics-snapshot")
def metrics_snapshot() -> dict[str, float]:
    r = get_redis()
    p7 = _celery_queue_length("doc:processing")
    if p7 is None:
        p7 = float(r.get("stats:celery_queue_doc_processing") or 0.0)
    p8 = pg_stat_numbackends()
    if p8 is None:
        p8 = float(r.get("stats:db_connections") or 6.0)
    processed_depth = float(r.llen("doc:processed"))
    uploads_last_min = float(r.get("stats:uploads_last_min") or 20.0)
    p1_rps = max(1.0, uploads_last_min / 60.0 * 20.0)
    p2_latency_p95 = float(r.get("stats:p95_latency") or 0.35)
    p3_replicas = float(os.getenv("DOC_SERVICE_REPLICAS", "2"))
    p4_error_ratio = float(r.get("stats:error_ratio") or 0.01)
    p5_cpu_cores = float(r.get("stats:cpu_cores") or 1.6)
    p6_memory_bytes = float(r.get("stats:memory_bytes") or 900_000_000)
    p7_queue_depth = p7 + processed_depth * 0.2
    return {
        "p1_rps": p1_rps,
        "p2_latency_p95": p2_latency_p95,
        "p3_replicas": p3_replicas,
        "p4_error_ratio": p4_error_ratio,
        "p5_cpu_cores": p5_cpu_cores,
        "p6_memory_bytes": p6_memory_bytes,
        "p7_queue_depth": p7_queue_depth,
        "p8_db_connections": p8,
    }


@app.get("/internal/recent-events")
def recent_events(limit: int = 30) -> dict[str, list[str]]:
    events = get_redis().lrange("events:recent", 0, max(0, limit - 1))
    lines: list[str] = []
    for e in events:
        try:
            obj = json.loads(e)
            lines.append(f"{obj.get('level', 'INFO')} {obj.get('service')} {obj.get('message')}")
        except json.JSONDecodeError:
            lines.append(e)
    return {"events": lines}


setup_instrumentation(app, "doc-service")
