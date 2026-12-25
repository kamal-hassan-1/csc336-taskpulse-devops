#!/usr/bin/env bash
set -euo pipefail

TARGET_APP="${1:-task-service}"
OUT_LOG="${2:-reports/fault_recovery.log}"
BASE_URL="${APP_BASE_URL:-http://127.0.0.1:30080}"

mkdir -p "$(dirname "$OUT_LOG")"

echo "=== Fault Tolerance & Recovery Test (${TARGET_APP}) ===" | tee "$OUT_LOG"
date -u +"Timestamp UTC: %Y-%m-%dT%H:%M:%SZ" | tee -a "$OUT_LOG"

OLD_POD=$(kubectl get pods -n taskpulse -l "app=${TARGET_APP}" -o jsonpath='{.items[0].metadata.name}')
echo "Pods BEFORE deletion:" | tee -a "$OUT_LOG"
kubectl get pods -n taskpulse -l "app=${TARGET_APP}" -o wide | tee -a "$OUT_LOG"

START_TS=$(date +%s)
echo "Deleting pod: ${OLD_POD} (simulating unexpected crash)..." | tee -a "$OUT_LOG"
kubectl delete pod "${OLD_POD}" -n taskpulse --wait=false | tee -a "$OUT_LOG"

sleep 2
echo "Pods DURING recovery:" | tee -a "$OUT_LOG"
kubectl get pods -n taskpulse -l "app=${TARGET_APP}" -o wide | tee -a "$OUT_LOG"

echo "Waiting for replacement pod to become Ready..." | tee -a "$OUT_LOG"
kubectl wait --for=condition=available deployment/"${TARGET_APP}" -n taskpulse --timeout=120s | tee -a "$OUT_LOG"
kubectl rollout status deployment/"${TARGET_APP}" -n taskpulse --timeout=120s | tee -a "$OUT_LOG"
END_TS=$(date +%s)
ELAPSED=$((END_TS - START_TS))

echo "Pods AFTER recovery (${ELAPSED}s elapsed):" | tee -a "$OUT_LOG"
kubectl get pods -n taskpulse -l "app=${TARGET_APP}" -o wide | tee -a "$OUT_LOG"

echo "Verifying application HTTP availability..." | tee -a "$OUT_LOG"
for i in 1 2 3; do
  CODE=$(curl -s -o /dev/null -w "%{http_code}" "${BASE_URL}/health" || echo "000")
  echo "  Health probe #${i}: HTTP ${CODE}" | tee -a "$OUT_LOG"
done

AUTH_CODE=$(curl -s -o /dev/null -w "%{http_code}" "${BASE_URL}/api/auth/stats" || echo "000")
echo "  Auth service via frontend proxy (/api/auth/stats): HTTP ${AUTH_CODE}" | tee -a "$OUT_LOG"
TASK_CODE=$(curl -s -o /dev/null -w "%{http_code}" "${BASE_URL}/api/tasks" || echo "000")
echo "  Task service via frontend proxy (/api/tasks, expects 401): HTTP ${TASK_CODE}" | tee -a "$OUT_LOG"
echo "Recovery complete in ${ELAPSED}s." | tee -a "$OUT_LOG"
