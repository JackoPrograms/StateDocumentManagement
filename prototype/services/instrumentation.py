"""OpenTelemetry + Prometheus metrics for FastAPI services (methodology: OTel, Jaeger, Prometheus)."""
from __future__ import annotations

import os
from typing import Any

from fastapi import FastAPI
from opentelemetry import trace
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from prometheus_fastapi_instrumentator import Instrumentator

_tracer_init = False


def setup_instrumentation(app: FastAPI, service_name: str) -> None:
    global _tracer_init
    # Keep compatibility with older prometheus-fastapi-instrumentator versions.
    try:
        inst = Instrumentator(
            should_group_status_codes=True,
            should_instrument_request_inprogress=True,
        )
    except TypeError:
        inst = Instrumentator(should_group_status_codes=True)
    inst.instrument(app)
    inst.expose(app, endpoint="/metrics", include_in_schema=False)

    if not _tracer_init:
        resource = Resource.create({"service.name": "gosdoc", "service.instance": service_name})
        provider = TracerProvider(resource=resource)
        endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://localhost:4317")
        if os.getenv("ENABLE_OTEL", "1") == "1":
            try:
                from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter

                provider.add_span_processor(
                    BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint, insecure=True))
                )
            except Exception:
                pass
        trace.set_tracer_provider(provider)
        if os.getenv("HTTPX_CLIENT_INSTRUMENT", "1") == "1":
            try:
                HTTPXClientInstrumentor().instrument()
            except Exception:
                pass
        _tracer_init = True

    FastAPIInstrumentor.instrument_app(
        app,
        tracer_provider=trace.get_tracer_provider(),
        excluded_urls=",".join(("/health", "/metrics")),
    )
