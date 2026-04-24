"""
Stage 8: generate a synthetic load scenario text via LLM (optional), print Locust-friendly hints.
Requires OPENAI_API_KEY for live generation; otherwise prints a static template.
"""
from __future__ import annotations

import os
import sys

import httpx


def main() -> None:
    key = os.getenv("OPENAI_API_KEY", "")
    if not key:
        print(
            "Static scenario: ramp POST /documents/upload with fixed owner, "
            "increase Locust users until p7 (celery queue) grows; "
            "watch hybrid detector and Qdrant.",
            file=sys.stderr,
        )
        return
    prompt = (
        "Propose 3 HTTP steps to stress a document API without changing auth, "
        "to grow queue depth and 5xx. One paragraph in Russian."
    )
    with httpx.Client(timeout=60.0) as c:
        r = c.post(
            f"{os.getenv('OPENAI_BASE_URL', 'https://api.openai.com/v1')}/chat/completions",
            headers={"Authorization": f"Bearer {key}"},
            json={
                "model": os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
                "messages": [{"role": "user", "content": prompt}],
            },
        )
    r.raise_for_status()
    print(r.json()["choices"][0]["message"]["content"])


if __name__ == "__main__":
    main()
