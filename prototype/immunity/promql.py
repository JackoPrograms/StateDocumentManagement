"""
PromQL templates from methodology (методика.md). Namespace: docs, app label via Prometheus scrape.
"""
from __future__ import annotations

# Methodology table: doc-service, namespace docs, datname docdb, queue doc:processing
DOC_APP_LABEL = 'app="doc-service"'
NAMESPACE = 'namespace="docs"'

P1_RPS = f'sum(rate(http_requests_total{{{DOC_APP_LABEL}}}[2m]))'
P2_P95 = (
    f"histogram_quantile(0.95, sum(rate(http_request_duration_seconds_bucket{{{DOC_APP_LABEL}}}[2m])) by (le))"
)
# kube-state-metrics: ready pods for doc-service
P3_REPLICAS = f'sum(kube_pod_status_ready{{{NAMESPACE}, pod=~"doc-service-.*"}})'
P4_5XX = (
    f"sum(rate(http_requests_total{{{DOC_APP_LABEL}, status=~\"5..\"}}[2m])) / "
    f"sum(rate(http_requests_total{{{DOC_APP_LABEL}}}[2m]))"
)
P5_CPU = f'sum(rate(container_cpu_usage_seconds_total{{{NAMESPACE}, container="doc-service"}}[2m]))'
P6_MEM = f'sum(container_memory_working_set_bytes{{{NAMESPACE}, container="doc-service"}})'
P7_CELERY = f'celery_queue_length{{queue="doc:processing"}}'
P8_PG = f'pg_stat_database_numbackends{{datname="docdb"}}'

ALL_KEYS = ("p1", "p2", "p3", "p4", "p5", "p6", "p7", "p8")
PROMQL = {
    "p1": P1_RPS,
    "p2": P2_P95,
    "p3": P3_REPLICAS,
    "p4": P4_5XX,
    "p5": P5_CPU,
    "p6": P6_MEM,
    "p7": P7_CELERY,
    "p8": P8_PG,
}
