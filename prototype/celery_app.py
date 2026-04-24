"""
Celery application for async document processing.
Queue names match methodology: doc:processing, doc:processed (via Redis list for notifications).
"""
from __future__ import annotations

import os

from celery import Celery

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")

app = Celery(
    "gosdoc",
    broker=REDIS_URL,
    backend=REDIS_URL,
    include=["worker.tasks"],
)

app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_routes={
        "worker.tasks.process_document": {"queue": "doc:processing"},
        "worker.tasks.notify_document_processed": {"queue": "doc:processed"},
    },
    # Methodology: celery-exporter reports celery_task_*; queue length via monitoring
    worker_send_task_events=True,
    task_send_sent_event=True,
)
