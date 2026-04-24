from __future__ import annotations

import random
from datetime import UTC, datetime, timedelta

from immunity.pipeline import SemanticImmunityPipeline, StateVector


def make_normal_state(ts: datetime) -> StateVector:
    p1 = random.uniform(30.0, 60.0)
    p2 = random.uniform(0.2, 0.45)
    p3 = random.choice([2.0, 3.0, 4.0])
    p4 = random.uniform(0.001, 0.015)
    p5 = random.uniform(1.0, 2.8)
    p6 = random.uniform(700_000_000, 1_300_000_000)
    p7 = random.uniform(4.0, 20.0)
    p8 = random.uniform(4.0, 12.0)
    return StateVector(ts, p1, p2, p3, p4, p5, p6, p7, p8)


def make_incident_state(ts: datetime) -> StateVector:
    p1 = random.uniform(55.0, 75.0)
    p2 = random.uniform(0.6, 1.1)
    p3 = 2.0
    p4 = random.uniform(0.07, 0.22)
    p5 = random.uniform(2.8, 4.0)
    p6 = random.uniform(1_400_000_000, 2_100_000_000)
    p7 = random.uniform(80.0, 220.0)
    p8 = random.uniform(15.0, 30.0)
    return StateVector(ts, p1, p2, p3, p4, p5, p6, p7, p8)


def run() -> None:
    pipeline = SemanticImmunityPipeline()
    start = datetime.now(UTC) - timedelta(minutes=120)
    normal_states = [make_normal_state(start + timedelta(minutes=i)) for i in range(90)]
    normal_invariants = [pipeline.compute_invariants(state) for state in normal_states]
    pipeline.train_tubes_iqr(normal_invariants, use_iqr=True)

    normal_semantic = []
    for i in range(90):
        normal_events = [
            f"INFO doc-service request completed in {random.uniform(0.1, 0.4):.3f}s",
            "INFO processing-worker task accepted",
            "WARN occasional retry external-adapter",
        ]
        normal_semantic.append(pipeline.encode_semantic_state(normal_events))
    pipeline.train_semantic_reference(normal_semantic)

    incident_state = make_incident_state(datetime.now(UTC))
    incident_invariants = pipeline.compute_invariants(incident_state)
    incident_events = [
        "ERROR doc-service timeout while saving metadata in postgres",
        "ERROR processing-worker queue depth spike and backlog growth",
        "WARN repeated failed requests from one source",
    ]
    incident_vector = pipeline.encode_semantic_state(incident_events)
    detection = pipeline.detect_hybrid(incident_invariants, incident_vector)
    print("Detection result:", detection)

    if detection["incident"]:
        action = pipeline.recommend_action(detection)
        pipeline.store_incident(
            semantic_vector=incident_vector,
            detection_result=detection,
            log_excerpt=" | ".join(incident_events),
            action=action,
        )
        print("Recommended action:", action)
        print("Incident persisted to Qdrant when available.")


if __name__ == "__main__":
    run()
