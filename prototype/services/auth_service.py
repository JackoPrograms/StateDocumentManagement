from datetime import UTC, datetime, timedelta

import jwt
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from services.common import JWT_SECRET
from services.instrumentation import setup_instrumentation

app = FastAPI(title="auth-service")


class AuthRequest(BaseModel):
    username: str
    password: str


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "auth-service"}


@app.post("/auth/token")
def issue_token(payload: AuthRequest) -> dict[str, str]:
    if payload.password != "password":
        raise HTTPException(status_code=401, detail="Invalid credentials")
    claims = {
        "sub": payload.username,
        "role": "operator",
        "exp": datetime.now(UTC) + timedelta(hours=2),
    }
    token = jwt.encode(claims, JWT_SECRET, algorithm="HS256")
    return {"access_token": token, "token_type": "bearer"}


setup_instrumentation(app, "auth-service")
