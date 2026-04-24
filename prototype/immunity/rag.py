"""RAG + LLM triage: cause hypothesis and action from context (methodology stage 7)."""
from __future__ import annotations

import json
import os
from typing import Any

import httpx

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_BASE = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")


def build_rag_context(
    detection: dict[str, Any],
    log_excerpt: str,
    similar: list[dict[str, Any]],
) -> str:
    parts = [
        "Violated invariants:",
        json.dumps(detection.get("violated_invariants", {}), ensure_ascii=False),
        f"semantic_distance: {detection.get('semantic_distance')}",
        f"threshold: {detection.get('semantic_threshold')}",
        "Log excerpt:",
        log_excerpt[:4000],
        "Top similar incidents (payload):",
        json.dumps(similar[:5], ensure_ascii=False),
    ]
    return "\n".join(parts)


def call_llm_rag(context: str) -> dict[str, Any]:
    if not OPENAI_API_KEY:
        return {
            "cause": "LLM disabled (set OPENAI_API_KEY); from context: formal/semantic hybrid fired.",
            "action": "restart_pod",
            "raw": "",
        }
    system = (
        "You are an SRE. Given monitoring context, output JSON only: "
        '{"cause":"str","action":"one of restart_pod, scale_up, isolation"}.'
    )
    prompt = f"Context:\n{context}\nAnswer JSON only."
    try:
        with httpx.Client(timeout=60.0) as client:
            r = client.post(
                f"{OPENAI_BASE.rstrip('/')}/chat/completions",
                headers={"Authorization": f"Bearer {OPENAI_API_KEY}", "Content-Type": "application/json"},
                json={
                    "model": MODEL,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": prompt},
                    ],
                    "temperature": 0.2,
                },
            )
        r.raise_for_status()
        content = r.json()["choices"][0]["message"]["content"]
        return json.loads(content) if content.strip().startswith("{") else {"cause": content, "action": "restart_pod"}
    except Exception as e:
        return {"cause": str(e), "action": "restart_pod", "raw": ""}
