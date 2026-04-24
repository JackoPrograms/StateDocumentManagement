import os

from pydantic import BaseModel


class ImmunityConfig(BaseModel):
    memory_limit_per_pod_bytes: int = 536_870_912
    tube_low_percentile: float = 0.5
    tube_high_percentile: float = 99.5
    semantic_distance_percentile: float = 99.0
    actions: tuple[str, ...] = ("restart_pod", "scale_up", "isolation")
    qdrant_url: str = os.getenv("QDRANT_URL", "http://localhost:6333")
    qdrant_collection: str = os.getenv("QDRANT_COLLECTION", "incidents")
    embedding_model: str = os.getenv("EMBEDDING_MODEL", "paraphrase-multilingual-MiniLM-L12-v2")
