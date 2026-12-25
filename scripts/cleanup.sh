#!/usr/bin/env bash
set -euo pipefail

DELAY_SECONDS="${CLEANUP_DELAY_SECONDS:-0}"
IMAGE_PREFIX="${IMAGE_PREFIX:-taskpulse}"

if [ "${DELAY_SECONDS}" -gt 0 ]; then
  echo "[cleanup] Waiting ${DELAY_SECONDS}s before cleanup for verification..."
  sleep "${DELAY_SECONDS}"
fi

echo "[cleanup] Stopping Docker Compose containers (if any)..."
docker compose down -v --remove-orphans 2>/dev/null || true

echo "[cleanup] Removing locally generated TaskPulse Docker images..."
for svc in auth-service task-service analytics-service frontend; do
  docker images --format '{{.Repository}}:{{.Tag}}' | grep -E "(${IMAGE_PREFIX}|taskpulse)/.*${svc}" | xargs -r docker rmi -f || true
done

echo "[cleanup] Deleting Kubernetes application and monitoring resources..."
kubectl delete -f k8s/hpa.yaml --ignore-not-found=true 2>/dev/null || true
kubectl delete -f k8s/frontend.yaml --ignore-not-found=true 2>/dev/null || true
kubectl delete -f k8s/analytics-service.yaml --ignore-not-found=true 2>/dev/null || true
kubectl delete -f k8s/task-service.yaml --ignore-not-found=true 2>/dev/null || true
kubectl delete -f k8s/auth-service.yaml --ignore-not-found=true 2>/dev/null || true
kubectl delete -f k8s/postgres.yaml --ignore-not-found=true 2>/dev/null || true
kubectl delete -f k8s/postgres-pv-pvc.yaml --ignore-not-found=true 2>/dev/null || true
kubectl delete -f k8s/configmap.yaml --ignore-not-found=true 2>/dev/null || true
kubectl delete -f k8s/secret.yaml --ignore-not-found=true 2>/dev/null || true
kubectl delete namespace taskpulse --ignore-not-found=true 2>/dev/null || true

kubectl delete -f k8s/monitoring/ --ignore-not-found=true 2>/dev/null || true
kubectl delete namespace monitoring --ignore-not-found=true 2>/dev/null || true

echo "[cleanup] Cleanup completed."
