"""
Load test (methodology stage 8): register document, upload, status.
Run: locust -f locustfile.py --host http://api-gateway:8000
"""
from __future__ import annotations

import random
import string

from locust import HttpUser, between, task


def _rand_name() -> str:
    return "".join(random.choices(string.ascii_lowercase, k=8)) + ".txt"


class GatewayUser(HttpUser):
    wait_time = between(0.5, 2.0)

    @task(3)
    def health(self) -> None:
        self.client.get("/health", name="health")

    @task(1)
    def upload_flow(self) -> None:
        files = {"file": (_rand_name(), b"test content " * 50, "text/plain")}
        data = {"owner": "loadtest"}
        r = self.client.post("/documents/upload", data=data, files=files, name="upload")
        if r.status_code == 200:
            j = r.json()
            did = j.get("doc_id")
            if did:
                self.client.get(f"/documents/{did}", name="get_doc")
