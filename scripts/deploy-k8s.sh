#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

echo "[deploy-k8s] Applying namespace, configmap, secrets, and persistent storage..."
kubectl apply -f k8s/namespace.yaml
kubectl apply -f k8s/configmap.yaml
kubectl apply -f k8s/secret.yaml
kubectl apply -f k8s/postgres-pv-pvc.yaml

echo "[deploy-k8s] Deploying PostgreSQL..."
kubectl apply -f k8s/postgres.yaml
kubectl rollout status deployment/postgres -n taskpulse --timeout=180s

echo "[deploy-k8s] Deploying TaskPulse microservices..."
kubectl apply -f k8s/auth-service.yaml
kubectl apply -f k8s/task-service.yaml
kubectl apply -f k8s/analytics-service.yaml
kubectl apply -f k8s/frontend.yaml

for deploy in auth-service task-service analytics-service frontend; do
  kubectl rollout status "deployment/${deploy}" -n taskpulse --timeout=180s
done

echo "[deploy-k8s] Applying HorizontalPodAutoscalers..."
kubectl apply -f k8s/hpa.yaml

echo "[deploy-k8s] Current TaskPulse cluster state:"
kubectl get all,pv,pvc,hpa -n taskpulse
