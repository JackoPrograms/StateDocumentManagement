#!/usr/bin/env bash
# Deploy GosDocumentFlow prototype to Kubernetes (methodology-compliant path).
# Prerequisites: kubectl configured, image gosdoc-prototype:latest available to the cluster
# (e.g. minikube: docker build -t gosdoc-prototype:latest . && minikube image load gosdoc-prototype:latest)

set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
K="$ROOT/k8s"

kubectl apply -f "$K/namespace.yaml"
kubectl apply -f "$K/configmap-env.yaml"
kubectl apply -f "$K/secrets.yaml"
kubectl apply -f "$K/infrastructure.yaml"
kubectl apply -f "$K/monitoring-jaeger-prometheus.yaml"
kubectl apply -f "$K/elasticsearch.yaml"
kubectl apply -f "$K/applications.yaml"

echo "Done. Check: kubectl get pods -n docs"
echo "Gateway (minikube): minikube service api-gateway -n docs --url"
