from __future__ import annotations

import os
from typing import Any

import httpx
from fastapi import FastAPI, File, Form, HTTPException, UploadFile

from services.instrumentation import setup_instrumentation

AUTH_URL = os.getenv("AUTH_URL", "http://auth-service:8001")
DOC_URL = os.getenv("DOC_URL", "http://doc-service:8002")

app = FastAPI(title="api-gateway")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "api-gateway"}


@app.post("/auth/token")
async def auth_token(body: dict[str, Any]) -> Any:
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.post(f"{AUTH_URL}/auth/token", json=body)
    if resp.status_code >= 400:
        raise HTTPException(status_code=resp.status_code, detail=resp.text)
    return resp.json()


@app.post("/documents/upload")
async def upload(owner: str = Form(...), file: UploadFile = File(...)) -> Any:
    data = {"owner": owner}
    files = {"file": (file.filename, await file.read(), file.content_type or "application/octet-stream")}
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(f"{DOC_URL}/documents/upload", data=data, files=files)
    if resp.status_code >= 400:
        raise HTTPException(status_code=resp.status_code, detail=resp.text)
    return resp.json()


@app.get("/documents/{doc_id}")
async def get_document(doc_id: str) -> Any:
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(f"{DOC_URL}/documents/{doc_id}")
    if resp.status_code >= 400:
        raise HTTPException(status_code=resp.status_code, detail=resp.text)
    return resp.json()


setup_instrumentation(app, "api-gateway")
