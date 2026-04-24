from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import numpy as np
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams

from immunity.config import ImmunityConfig

try:
    from sentence_transformers import SentenceTransformer
except Exception:  # pragma: no cover
    SentenceTransformer = None


@dataclass
class StateVector:
    timestamp: datetime
    p1_rps: float
    p2_latency_p95: float
    p3_replicas: float
    p4_error_ratio: float
    p5_cpu_cores: float
    p6_memory_bytes: float
    p7_queue_depth: float
    p8_db_connections: float


@dataclass
class Invariants:
    pi1: float
    pi2: float
    pi3: float
    pi4: float

    def as_dict(self) -> dict[str, float]:
        return {
            "pi1": self.pi1,
            "pi2": self.pi2,
            "pi3": self.pi3,
            "pi4": self.pi4,
        }


class SemanticImmunityPipeline:
    def __init__(self, config: ImmunityConfig | None = None) -> None:
        self.config = config or ImmunityConfig()
        self.tubes: dict[str, tuple[float, float]] = {}
        self.e_etalon: np.ndarray | None = None
        self.d_thresh: float | None = None
        self._encoder = self._build_encoder()
        self._qdrant = self._build_qdrant()

    def _build_encoder(self) -> Any:
        if os.getenv("USE_SENTENCE_TRANSFORMER", "0") != "1":
            return None
        if SentenceTransformer is None:
            return None
        try:
            return SentenceTransformer(self.config.embedding_model)
        except Exception:
            return None

    def _build_qdrant(self) -> QdrantClient | None:
        try:
            client = QdrantClient(url=self.config.qdrant_url)
            collections = [c.name for c in client.get_collections().collections]
            if self.config.qdrant_collection not in collections:
                client.create_collection(
                    collection_name=self.config.qdrant_collection,
                    vectors_config=VectorParams(size=384, distance=Distance.COSINE),
                )
            return client
        except Exception:
            return None

    def compute_invariants(self, state: StateVector) -> Invariants:
        pi1 = (state.p1_rps * state.p2_latency_p95) / max(1.0, state.p3_replicas)
        pi2 = state.p4_error_ratio * pi1
        memory_ratio = state.p6_memory_bytes / (
            max(1.0, state.p3_replicas) * self.config.memory_limit_per_pod_bytes
        )
        pi3 = memory_ratio / max(1e-9, state.p1_rps * state.p2_latency_p95)
        pi4 = state.p7_queue_depth / max(1.0, state.p1_rps * state.p2_latency_p95)
        return Invariants(pi1=pi1, pi2=pi2, pi3=pi3, pi4=pi4)

    def train_tubes(self, invariants_history: list[Invariants]) -> dict[str, tuple[float, float]]:
        if not invariants_history:
            raise ValueError("Invariant history is empty.")
        matrix = {k: np.array([inv.as_dict()[k] for inv in invariants_history]) for k in ("pi1", "pi2", "pi3", "pi4")}
        tubes: dict[str, tuple[float, float]] = {}
        for key, values in matrix.items():
            low = float(np.percentile(values, self.config.tube_low_percentile))
            high = float(np.percentile(values, self.config.tube_high_percentile))
            tubes[key] = (low, high)
        self.tubes = tubes
        return tubes

    def train_tubes_iqr(
        self,
        invariants_history: list[Invariants],
        use_iqr: bool = True,
    ) -> dict[str, tuple[float, float]]:
        from immunity.training import tubes_from_history

        t = tubes_from_history(
            invariants_history,
            low_p=self.config.tube_low_percentile,
            high_p=self.config.tube_high_percentile,
            use_iqr=use_iqr,
        )
        self.tubes = t
        return t

    def encode_semantic_state(self, events: list[str]) -> np.ndarray:
        if not events:
            return np.zeros(384, dtype=float)
        if self._encoder is None:
            # Deterministic fallback: hash-like vector so pipeline keeps working offline.
            vec = np.zeros(384, dtype=float)
            for event in events:
                for idx, ch in enumerate(event.encode("utf-8")):
                    vec[idx % 384] += ch / 255.0
            norm = np.linalg.norm(vec)
            return vec / norm if norm > 0 else vec
        embeddings = self._encoder.encode(events, normalize_embeddings=True)
        return np.mean(np.array(embeddings), axis=0)

    def train_semantic_reference(self, normal_vectors: list[np.ndarray]) -> tuple[np.ndarray, float]:
        if not normal_vectors:
            raise ValueError("Normal semantic vectors are empty.")
        stacked = np.vstack(normal_vectors)
        etalon = np.mean(stacked, axis=0)
        etalon_norm = np.linalg.norm(etalon)
        if etalon_norm > 0:
            etalon = etalon / etalon_norm
        distances = np.array([self.cosine_distance(v, etalon) for v in stacked])
        d_thresh = float(np.percentile(distances, self.config.semantic_distance_percentile))
        d_thresh = max(d_thresh, 0.05)
        self.e_etalon = etalon
        self.d_thresh = d_thresh
        return etalon, d_thresh

    @staticmethod
    def cosine_distance(v1: np.ndarray, v2: np.ndarray) -> float:
        denom = max(np.linalg.norm(v1) * np.linalg.norm(v2), 1e-9)
        return float(1.0 - (np.dot(v1, v2) / denom))

    def detect_hybrid(self, invariants: Invariants, semantic_vector: np.ndarray) -> dict[str, Any]:
        if not self.tubes or self.e_etalon is None or self.d_thresh is None:
            raise RuntimeError("Pipeline is not trained yet.")
        violated = {}
        for name, value in invariants.as_dict().items():
            low, high = self.tubes[name]
            if value < low or value > high:
                violated[name] = {"value": value, "tube": [low, high]}
        semantic_distance = self.cosine_distance(semantic_vector, self.e_etalon)
        semantic_violation = semantic_distance > self.d_thresh
        is_incident = bool(violated) or semantic_violation
        return {
            "incident": is_incident,
            "violated_invariants": violated,
            "semantic_distance": semantic_distance,
            "semantic_threshold": self.d_thresh,
            "semantic_violation": semantic_violation,
        }

    def recommend_action(self, detection_result: dict[str, Any]) -> str:
        if detection_result["violated_invariants"].get("pi4"):
            return "scale_up"
        if detection_result["violated_invariants"].get("pi2"):
            return "restart_pod"
        if detection_result["semantic_violation"]:
            return "isolation"
        return "restart_pod"

    def search_similar(self, semantic_vector: np.ndarray, limit: int = 5) -> list[dict[str, Any]]:
        if self._qdrant is None:
            return []
        res = self._qdrant.search(
            collection_name=self.config.qdrant_collection,
            query_vector=semantic_vector.astype(float).tolist(),
            limit=limit,
        )
        return [
            {"id": h.id, "score": h.score, "payload": h.payload or {}}
            for h in res
        ]

    def store_incident(
        self,
        semantic_vector: np.ndarray,
        detection_result: dict[str, Any],
        log_excerpt: str,
        action: str,
    ) -> int | None:
        if self._qdrant is None:
            return None
        point_id = int(datetime.now(UTC).timestamp() * 1_000_000)
        payload = {
            "timestamp": datetime.now(UTC).isoformat(),
            "violated_invariants": detection_result["violated_invariants"],
            "semantic_distance": detection_result["semantic_distance"],
            "semantic_threshold": detection_result["semantic_threshold"],
            "log_excerpt": log_excerpt[:2_000],
            "action": action,
        }
        self._qdrant.upsert(
            collection_name=self.config.qdrant_collection,
            points=[
                PointStruct(
                    id=point_id,
                    vector=semantic_vector.astype(float).tolist(),
                    payload=payload,
                )
            ],
        )
        return point_id
