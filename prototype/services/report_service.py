from fastapi import FastAPI

from services.instrumentation import setup_instrumentation

app = FastAPI(title="report-service")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "report-service"}


@app.get("/reports/summary")
def summary() -> dict[str, str]:
    return {"status": "todo", "message": "report generation stub is active"}


setup_instrumentation(app, "report-service")
