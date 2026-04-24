# Deploy GosDocumentFlow prototype to Kubernetes (methodology-compliant path).
# Prerequisites: kubectl in PATH, cluster context set, image gosdoc-prototype:latest in cluster
# Example: docker build -t gosdoc-prototype:latest .
#          minikube image load gosdoc-prototype:latest

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$K = Join-Path $Root "k8s"

kubectl apply -f (Join-Path $K "namespace.yaml")
kubectl apply -f (Join-Path $K "configmap-env.yaml")
kubectl apply -f (Join-Path $K "secrets.yaml")
kubectl apply -f (Join-Path $K "infrastructure.yaml")
kubectl apply -f (Join-Path $K "monitoring-jaeger-prometheus.yaml")
kubectl apply -f (Join-Path $K "elasticsearch.yaml")
kubectl apply -f (Join-Path $K "applications.yaml")

Write-Host "Done. kubectl get pods -n docs"
Write-Host "Gateway (minikube): minikube service api-gateway -n docs --url"
