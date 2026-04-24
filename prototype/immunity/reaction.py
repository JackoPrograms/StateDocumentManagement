"""Execute adaptive reaction via Kubernetes API (methodology stage 7)."""
from __future__ import annotations

import os
import time
from typing import Any

_NS = os.getenv("IMMUNITY_NAMESPACE", "docs")
_DEPLOY = os.getenv("DOC_SERVICE_DEPLOYMENT", "doc-service")


def _client():
    from kubernetes import client, config

    try:
        config.load_incluster_config()
    except Exception:
        try:
            config.load_kube_config()
        except Exception as e:  # pragma: no cover
            raise RuntimeError("Kubernetes config not found") from e
    return client


def execute_action(
    action: str, namespace: str | None = None, deployment: str | None = None
) -> dict[str, Any]:
    ns = namespace or _NS
    dep = deployment or _DEPLOY
    c = _client()
    apps = c.AppsV1Api()
    core = c.CoreV1Api()

    if action == "scale_up":
        d = apps.read_namespaced_deployment(name=dep, namespace=ns)
        cur = d.spec.replicas or 2
        d.spec.replicas = min(cur + 1, 20)
        apps.patch_namespaced_deployment(name=dep, namespace=ns, body=d)
        return {"action": action, "replicas": d.spec.replicas}

    if action == "restart_pod":
        pods = core.list_namespaced_pod(namespace=ns, label_selector="app=doc-service")
        for pod in pods.items or []:
            if pod.metadata and pod.metadata.name:
                core.delete_namespaced_pod(name=pod.metadata.name, namespace=ns, grace_period_seconds=10)
                return {"action": action, "pod": pod.metadata.name}
        return {"action": action, "error": "no doc-service pod found"}

    if action == "isolation":
        net = c.NetworkingV1Api()
        from kubernetes.client import V1NetworkPolicy, V1NetworkPolicySpec, V1ObjectMeta

        name = f"immunity-isolate-{int(time.time())}"
        pol = V1NetworkPolicy(
            api_version="networking.k8s.io/v1",
            kind="NetworkPolicy",
            metadata=V1ObjectMeta(name=name, namespace=ns, labels={"app": "immunity-temp"}),
            spec=V1NetworkPolicySpec(
                pod_selector={"matchLabels": {"app": "doc-service"}},
                policy_types=["Ingress"],
                ingress=[],
            ),
        )
        try:
            net.create_namespaced_network_policy(namespace=ns, body=pol)
        except Exception as exc:  # pragma: no cover
            return {"action": action, "error": str(exc)}
        return {"action": action, "networkpolicy": name}

    return {"action": "noop", "message": f"Unknown action {action}"}


def verify_recovery(
    in_tubes: bool, semantic_ok: bool, max_wait_sec: int = 300, poll: float = 15.0
) -> bool:
    t0 = time.time()
    while time.time() - t0 < max_wait_sec:
        if in_tubes and semantic_ok:
            return True
        time.sleep(poll)
    return in_tubes and semantic_ok
