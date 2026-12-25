#!/usr/bin/env bash
set -euo pipefail

BASE_URL="${APP_BASE_URL:-http://127.0.0.1:30080}"
OUT_DIR="reports"
mkdir -p "$OUT_DIR"

echo "=== Running Workload Generation & HPA Scaling Experiments ==="

# 1. Baseline load (single replica, light workload)
echo "[1/3] Baseline load: 5 users, 1/s spawn, 30s (HPA idle / 1 replica)..."
kubectl patch hpa analytics-service-hpa -n taskpulse --type merge -p '{"spec":{"minReplicas":1,"maxReplicas":1}}' >/dev/null
kubectl scale deployment analytics-service -n taskpulse --replicas=1 >/dev/null
kubectl rollout status deployment/analytics-service -n taskpulse --timeout=60s

locust -f loadtest/locustfile.py \
  --host "$BASE_URL" \
  --headless -u 5 -r 2 -t 30s \
  --csv="${OUT_DIR}/locust_normal" \
  --html="${OUT_DIR}/locust_normal.html"

# 2. High load BEFORE horizontal scaling (locked at 1 replica)
echo "[2/3] High load BEFORE HPA (locked at 1 replica): 25 users, 5/s spawn, 45s..."
locust -f loadtest/locustfile.py \
  --host "$BASE_URL" \
  --headless -u 25 -r 5 -t 45s \
  --csv="${OUT_DIR}/locust_heavy_before_hpa" \
  --html="${OUT_DIR}/locust_heavy_before_hpa.html"

# 3. Re-enable HPA (1..4 replicas @ 45% CPU) and run sustained ramp with live replica telemetry
echo "[3/3] High load WITH HPA enabled (1..4 replicas, target 45% CPU): 30 users, 5/s spawn, 120s..."
kubectl patch hpa analytics-service-hpa -n taskpulse --type merge -p '{"spec":{"minReplicas":1,"maxReplicas":4}}' >/dev/null

TELEMETRY="${OUT_DIR}/hpa_telemetry.csv"
echo "elapsed_s,desired_replicas,current_replicas,cpu_percent" > "$TELEMETRY"
START_TS=$(date +%s)

locust -f loadtest/locustfile.py \
  --host "$BASE_URL" \
  --headless -u 30 -r 5 -t 120s \
  --csv="${OUT_DIR}/locust_heavy_with_hpa" \
  --html="${OUT_DIR}/locust_heavy_with_hpa.html" &
LOCUST_PID=$!

while kill -0 "$LOCUST_PID" 2>/dev/null; do
  NOW=$(date +%s)
  ELAPSED=$((NOW - START_TS))
  DESIRED=$(kubectl get hpa analytics-service-hpa -n taskpulse -o jsonpath='{.status.desiredReplicas}' 2>/dev/null || echo "1")
  CURRENT=$(kubectl get hpa analytics-service-hpa -n taskpulse -o jsonpath='{.status.currentReplicas}' 2>/dev/null || echo "1")
  CPU=$(kubectl get hpa analytics-service-hpa -n taskpulse -o jsonpath='{.status.currentMetrics[0].resource.current.averageUtilization}' 2>/dev/null || echo "0")
  echo "${ELAPSED},${DESIRED:-1},${CURRENT:-1},${CPU:-0}" >> "$TELEMETRY"
  sleep 5
done
wait "$LOCUST_PID" || true

# 4. Run post-scale comparison at steady scaled replicas
echo "[4/4] Capturing steady-state AFTER horizontal scaling: 25 users, 5/s spawn, 45s..."
kubectl get hpa -n taskpulse > "${OUT_DIR}/hpa_peak_status.txt"
kubectl get pods -n taskpulse -l app=analytics-service -o wide >> "${OUT_DIR}/hpa_peak_status.txt"

locust -f loadtest/locustfile.py \
  --host "$BASE_URL" \
  --headless -u 25 -r 5 -t 45s \
  --csv="${OUT_DIR}/locust_heavy_after_hpa" \
  --html="${OUT_DIR}/locust_heavy_after_hpa.html"

echo "=== Experiments complete! Files in ${OUT_DIR}/ ==="
ls -lh "${OUT_DIR}/locust_"* "${TELEMETRY}" "${OUT_DIR}/hpa_peak_status.txt"
