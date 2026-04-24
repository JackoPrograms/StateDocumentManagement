from fastapi import FastAPI

from services.instrumentation import setup_instrumentation

app = FastAPI(title="external-adapter")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "external-adapter"}


@app.get("/external/ping")
def external_ping() -> dict[str, str]:
    return {"result": "ok", "target": "smev/esia-mock"}


setup_instrumentation(app, "external-adapter")
