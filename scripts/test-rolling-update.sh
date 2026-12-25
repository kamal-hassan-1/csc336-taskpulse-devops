#!/usr/bin/env bash
set -euo pipefail

BASE_URL="${APP_BASE_URL:-http://127.0.0.1:30080}"
OUT_LOG="${1:-reports/rolling_update.log}"
PROBE_LOG="${2:-reports/rolling_update_probes.csv}"

mkdir -p "$(dirname "$OUT_LOG")" "$(dirname "$PROBE_LOG")"

echo "=== Rolling Update Experiment (v1.0.0 -> v2.0.0) ===" | tee "$OUT_LOG"
echo "timestamp,http_code,version_header" > "$PROBE_LOG"

echo "Before update:" | tee -a "$OUT_LOG"
kubectl get deploy task-service frontend -n taskpulse -o custom-columns=NAME:.metadata.name,REPLICAS:.spec.replicas,AVAILABLE:.status.availableReplicas,STRATEGY:.spec.strategy.type | tee -a "$OUT_LOG"
kubectl get configmap taskpulse-config -n taskpulse -o jsonpath='{.data.APP_VERSION}' | xargs -I{} echo "Current APP_VERSION: {}" | tee -a "$OUT_LOG"

# Start background zero-downtime probe loop
(
  while [ ! -f /tmp/stop_rollout_probe ]; do
    TS=$(date +%s.%N)
    RESP=$(curl -s -D - -o /dev/null --max-time 2 "${BASE_URL}/api/tasks" 2>/dev/null || true)
    CODE=$(echo "$RESP" | awk 'NR==1{print $2}')
    VER=$(echo "$RESP" | awk -F': ' 'tolower($1)=="x-app-version"{gsub("\r","",$2); print $2}')
    echo "${TS},${CODE:-000},${VER:-unknown}" >> "$PROBE_LOG"
    sleep 0.25
  done
) &
PROBE_PID=$!
rm -f /tmp/stop_rollout_probe

echo "Patching APP_VERSION to 2.0.0 and triggering rolling restart of task-service & frontend..." | tee -a "$OUT_LOG"
kubectl patch configmap taskpulse-config -n taskpulse --type merge -p '{"data":{"APP_VERSION":"2.0.0"}}' | tee -a "$OUT_LOG"
kubectl rollout restart deployment/task-service deployment/frontend -n taskpulse | tee -a "$OUT_LOG"
kubectl set env deployment/task-service APP_VERSION=2.0.0 -n taskpulse | tee -a "$OUT_LOG"
kubectl set env deployment/frontend APP_VERSION=2.0.0 -n taskpulse | tee -a "$OUT_LOG"

kubectl rollout status deployment/task-service -n taskpulse --timeout=120s | tee -a "$OUT_LOG"
kubectl rollout status deployment/frontend -n taskpulse --timeout=120s | tee -a "$OUT_LOG"

sleep 2
touch /tmp/stop_rollout_probe
wait "$PROBE_PID" || true
rm -f /tmp/stop_rollout_probe

echo "After update:" | tee -a "$OUT_LOG"
curl -s "${BASE_URL}/version" | tee -a "$OUT_LOG"; echo "" | tee -a "$OUT_LOG"
TOTAL=$(tail -n +2 "$PROBE_LOG" | wc -l)
FAILS=$(tail -n +2 "$PROBE_LOG" | awk -F',' '$2 != "401" && $2 != "200" {c++} END{print c+0}')
echo "Continuous probes sent: ${TOTAL} | Non-(200/401) failures: ${FAILS}" | tee -a "$OUT_LOG"
echo "Rollout history for task-service:" | tee -a "$OUT_LOG"
kubectl rollout history deployment/task-service -n taskpulse | tee -a "$OUT_LOG"
