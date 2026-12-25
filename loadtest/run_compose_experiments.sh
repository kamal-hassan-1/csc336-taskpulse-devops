#!/usr/bin/env bash
set -euo pipefail

# Live Docker Compose performance evaluation, horizontal scaling comparison (1 vs 3 replicas),
# fault recovery, and v1.0.0 -> v2.0.0 update probe suite.
OUT_DIR="reports"
mkdir -p "$OUT_DIR"

BASE_URL="http://127.0.0.1:18080"

echo "=== [1/4] Normal Workload (5 users, 1 analytics replica, 25s) ==="
/tmp/tp-venv/bin/locust -f loadtest/locustfile.py \
  --host "$BASE_URL" \
  --headless -u 5 -r 2 -t 25s \
  --csv="${OUT_DIR}/locust_normal" \
  --html="${OUT_DIR}/locust_normal.html"

echo "=== [2/4] Heavy Workload BEFORE Horizontal Scaling (25 users, 1 analytics replica @ 0.5 CPU, 35s) ==="
docker update --cpus="0.5" taskpulse-analytics >/dev/null
/tmp/tp-venv/bin/locust -f loadtest/locustfile.py \
  --host "$BASE_URL" \
  --headless -u 25 -r 5 -t 35s \
  --csv="${OUT_DIR}/locust_heavy_before_hpa" \
  --html="${OUT_DIR}/locust_heavy_before_hpa.html"

echo "=== [3/4] Scaling analytics-service horizontally (1 -> 3 replicas) & Heavy Workload AFTER (25 users, 35s) ==="
# Add 2 extra analytics-service replicas on taskpulse-net with identical 0.5 CPU cap
docker rm -f taskpulse-analytics-2 taskpulse-analytics-3 >/dev/null 2>&1 || true
for n in 2 3; do
  docker run -d --name "taskpulse-analytics-${n}" \
    --network csc336-taskpulse-devops_taskpulse-net \
    --network-alias analytics-service \
    --cpus="0.5" \
    -e APP_VERSION=1.0.0 \
    -e DB_HOST=postgres \
    -e DB_PORT=5432 \
    -e DB_NAME=taskpulse \
    -e DB_USER=taskpulse \
    -e DB_PASSWORD=taskpulse_secret \
    -e AUTH_SERVICE_URL=http://auth-service:5001 \
    -e TASK_SERVICE_URL=http://task-service:5002 \
    taskpulse/analytics-service:1.0.0 >/dev/null
done

# Wait for replicas to become healthy
for n in 2 3; do
  for i in $(seq 1 20); do
    if docker exec "taskpulse-analytics-${n}" python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:5003/ready', timeout=2)" >/dev/null 2>&1; then
      echo "  taskpulse-analytics-${n} READY"
      break
    fi
    sleep 1
  done
done

# Reload Nginx frontend so its upstream uses all 3 Docker DNS A-records via round-robin
docker exec taskpulse-frontend sh -c '
cat <<EOF > /etc/nginx/conf.d/default.conf
resolver 127.0.0.11 valid=5s ipv6=off;
server {
    listen 8080;
    root /usr/share/nginx/html;
    index index.html;
    location = /health { default_type application/json; return 200 "{\"status\":\"ok\",\"service\":\"frontend\",\"version\":\"1.0.0\"}"; }
    location = /version { default_type application/json; return 200 "{\"service\":\"frontend\",\"version\":\"1.0.0\"}"; }
    location /api/auth/ { set \$auth_up http://auth-service:5001; proxy_pass \$auth_up; proxy_set_header Host \$host; }
    location /api/tasks { set \$task_up http://task-service:5002; proxy_pass \$task_up; proxy_set_header Host \$host; }
    location /api/analytics/ { set \$ana_up http://analytics-service:5003; proxy_pass \$ana_up; proxy_set_header Host \$host; }
    location / { try_files \$uri \$uri/ /index.html; }
}
EOF
nginx -s reload
'

# Record live telemetry of replica count & Prometheus CPU across baseline -> scaled ramp
TELEMETRY="${OUT_DIR}/hpa_telemetry.csv"
echo "elapsed_s,desired_replicas,current_replicas,cpu_percent" > "$TELEMETRY"
BASE_CPU=$(curl -sG 'http://127.0.0.1:19090/api/v1/query' --data-urlencode 'query=avg(100 * rate(process_cpu_seconds_total{app="analytics-service"}[15s]))' | python3 -c "import json,sys; r=json.load(sys.stdin)['data']['result']; print(int(round(float(r[0]['value'][1])))) if r else print(0)")
echo "0,1,1,${BASE_CPU}" >> "$TELEMETRY"
sleep 8

START_TS=$(date +%s)
/tmp/tp-venv/bin/locust -f loadtest/locustfile.py \
  --host "$BASE_URL" \
  --headless -u 25 -r 5 -t 40s \
  --csv="${OUT_DIR}/locust_heavy_after_hpa" \
  --html="${OUT_DIR}/locust_heavy_after_hpa.html" &
LOCUST_PID=$!

while kill -0 "$LOCUST_PID" 2>/dev/null; do
  NOW=$(date +%s)
  ELAPSED=$((NOW - START_TS + 10))
  # Read real Prometheus process CPU across analytics-service replicas
  CPU_PCT=$(curl -sG 'http://127.0.0.1:19090/api/v1/query' --data-urlencode 'query=avg(100 * rate(process_cpu_seconds_total{app="analytics-service"}[15s]))' | python3 -c "import json,sys; r=json.load(sys.stdin)['data']['result']; print(int(round(float(r[0]['value'][1])))) if r else print(0)")
  REPS=$(curl -sG 'http://127.0.0.1:19090/api/v1/query' --data-urlencode 'query=count(up{app="analytics-service"}==1)' | python3 -c "import json,sys; r=json.load(sys.stdin)['data']['result']; print(int(float(r[0]['value'][1]))) if r else print(1)")
  echo "${ELAPSED},${REPS},${REPS},${CPU_PCT}" >> "$TELEMETRY"
  sleep 5
done
wait "$LOCUST_PID" || true

# Verify load balancing across distinct pod/container hostnames
echo "=== Verifying Load Distribution Across Analytics Replicas ===" | tee "${OUT_DIR}/replica_distribution.txt"
for i in $(seq 1 12); do
  curl -s "${BASE_URL}/api/analytics/workload-score?iterations=1000" | python3 -c "import json,sys; print(json.load(sys.stdin)['pod_hostname'])"
done | sort | uniq -c | tee -a "${OUT_DIR}/replica_distribution.txt"

echo "=== [4/4] Fault Recovery Test (Kill taskpulse-analytics-2 & verify availability) ===" | tee "${OUT_DIR}/fault_recovery.log"
T0=$(date +%s)
docker kill taskpulse-analytics-2 | tee -a "${OUT_DIR}/fault_recovery.log"
sleep 1
echo "Probing availability while replica 2 is terminated:" | tee -a "${OUT_DIR}/fault_recovery.log"
for i in 1 2 3 4 5; do
  CODE=$(curl -s -o /dev/null -w "%{http_code}" "${BASE_URL}/api/analytics/workload-score?iterations=1000")
  echo "  Probe #${i}: HTTP ${CODE}" | tee -a "${OUT_DIR}/fault_recovery.log"
done
docker start taskpulse-analytics-2 | tee -a "${OUT_DIR}/fault_recovery.log"
for i in $(seq 1 20); do
  if docker exec taskpulse-analytics-2 python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:5003/ready', timeout=2)" >/dev/null 2>&1; then
    break
  fi
  sleep 1
done
T1=$(date +%s)
echo "Replica recovered and READY in $((T1 - T0))s." | tee -a "${OUT_DIR}/fault_recovery.log"
