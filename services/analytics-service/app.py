import hashlib
import os
import time
from functools import wraps

import psycopg2
from psycopg2.extras import RealDictCursor
import requests
from flask import Flask, g, jsonify, request
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

SERVICE_NAME = "analytics-service"
APP_VERSION = os.environ.get("APP_VERSION", "1.0.0")
AUTH_SERVICE_URL = os.environ.get("AUTH_SERVICE_URL", "http://auth-service:5001").rstrip("/")
TASK_SERVICE_URL = os.environ.get("TASK_SERVICE_URL", "http://task-service:5002").rstrip("/")

REQUEST_COUNT = Counter(
    "http_requests_total",
    "Total HTTP requests",
    ["service", "method", "endpoint", "status"],
)
REQUEST_LATENCY = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["service", "method", "endpoint"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
)
REQUESTS_IN_FLIGHT = Gauge(
    "http_requests_in_flight",
    "Number of HTTP requests currently in flight",
    ["service"],
)
INTERSERVICE_CALLS = Counter(
    "taskpulse_interservice_calls_total",
    "Total inter-service HTTP calls",
    ["source", "target", "status"],
)
ANALYTICS_COMPUTATIONS = Counter(
    "taskpulse_analytics_computations_total",
    "Total analytics computation runs",
    ["mode"],
)
APP_INFO = Gauge(
    "app_info",
    "Application version info",
    ["service", "version"],
)
APP_INFO.labels(service=SERVICE_NAME, version=APP_VERSION).set(1)


def get_db_config():
    return {
        "host": os.environ.get("DB_HOST", "postgres"),
        "port": int(os.environ.get("DB_PORT", "5432")),
        "dbname": os.environ.get("DB_NAME", "taskpulse"),
        "user": os.environ.get("DB_USER", "taskpulse"),
        "password": os.environ.get("DB_PASSWORD", "taskpulse_secret"),
    }


def get_connection():
    return psycopg2.connect(**get_db_config(), cursor_factory=RealDictCursor)


def init_db(retries=15, delay=2):
    last_error = None
    for attempt in range(1, retries + 1):
        try:
            with get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        CREATE TABLE IF NOT EXISTS analytics_snapshots (
                            id SERIAL PRIMARY KEY,
                            user_id INTEGER NOT NULL,
                            total_tasks INTEGER NOT NULL,
                            completion_rate DOUBLE PRECISION NOT NULL,
                            workload_index DOUBLE PRECISION NOT NULL,
                            created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
                        );
                        CREATE INDEX IF NOT EXISTS idx_snapshots_user_id ON analytics_snapshots(user_id);
                        """
                    )
                conn.commit()
            return True
        except Exception as exc:
            last_error = exc
            if attempt < retries:
                time.sleep(delay)
    raise RuntimeError(f"Failed to initialize analytics database after {retries} attempts: {last_error}")


def check_db_ready():
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1;")
            return cur.fetchone() is not None


def compute_summary(stats):
    total = int(stats.get("total", 0))
    by_status = stats.get("by_status", {})
    by_priority = stats.get("by_priority", {})
    done = int(by_status.get("done", 0))
    in_progress = int(by_status.get("in_progress", 0))
    todo = int(by_status.get("todo", 0))
    high = int(by_priority.get("high", 0))
    medium = int(by_priority.get("medium", 0))
    low = int(by_priority.get("low", 0))

    completion_rate = round((done / total) * 100.0, 1) if total > 0 else 0.0
    raw_weight = (high * 3.0) + (medium * 2.0) + (low * 1.0)
    active_ratio = (todo + 0.5 * in_progress) / total if total > 0 else 0.0
    workload_index = round(raw_weight * (0.5 + active_ratio), 2)

    if workload_index >= 12:
        pressure = "High"
    elif workload_index >= 5:
        pressure = "Moderate"
    elif total > 0:
        pressure = "Light"
    else:
        pressure = "Idle"

    return {
        "total_tasks": total,
        "by_status": {"todo": todo, "in_progress": in_progress, "done": done},
        "by_priority": {"high": high, "medium": medium, "low": low},
        "completion_rate": completion_rate,
        "workload_index": workload_index,
        "pressure_level": pressure,
    }


def run_risk_digest(iterations=12000, seed_text="taskpulse"):
    # Uses OpenSSL PBKDF2 (releases Python GIL) to simulate CPU-bound scoring work
    # for reproducible Kubernetes HPA autoscaling experiments.
    clamped = max(1000, min(int(iterations), 80000))
    digest = hashlib.pbkdf2_hmac("sha256", seed_text.encode("utf-8"), b"taskpulse-salt", clamped)
    return digest.hex()[:16], clamped


def create_app(init_database=True):
    app = Flask(__name__)
    app.config["AUTH_SERVICE_URL"] = AUTH_SERVICE_URL
    app.config["TASK_SERVICE_URL"] = TASK_SERVICE_URL
    app.config["APP_VERSION"] = APP_VERSION

    if init_database:
        init_db()

    @app.before_request
    def _before_request():
        g.start_time = time.perf_counter()
        if request.path != "/metrics":
            REQUESTS_IN_FLIGHT.labels(service=SERVICE_NAME).inc()

    @app.after_request
    def _after_request(response):
        endpoint = request.url_rule.rule if request.url_rule else request.path
        if request.path != "/metrics":
            elapsed = time.perf_counter() - getattr(g, "start_time", time.perf_counter())
            REQUEST_COUNT.labels(
                service=SERVICE_NAME,
                method=request.method,
                endpoint=endpoint,
                status=str(response.status_code),
            ).inc()
            REQUEST_LATENCY.labels(
                service=SERVICE_NAME,
                method=request.method,
                endpoint=endpoint,
            ).observe(elapsed)
            REQUESTS_IN_FLIGHT.labels(service=SERVICE_NAME).dec()
        response.headers["X-Service"] = SERVICE_NAME
        response.headers["X-App-Version"] = app.config["APP_VERSION"]
        return response

    def require_auth(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            auth_header = request.headers.get("Authorization", "")
            if not auth_header.startswith("Bearer "):
                return jsonify({"error": "Authentication required."}), 401
            try:
                resp = requests.get(
                    f"{app.config['AUTH_SERVICE_URL']}/api/auth/verify",
                    headers={"Authorization": auth_header},
                    timeout=3,
                )
                INTERSERVICE_CALLS.labels(
                    source=SERVICE_NAME,
                    target="auth-service",
                    status=str(resp.status_code),
                ).inc()
            except requests.RequestException as exc:
                INTERSERVICE_CALLS.labels(
                    source=SERVICE_NAME,
                    target="auth-service",
                    status="error",
                ).inc()
                return jsonify({"error": f"Auth service unavailable: {exc}"}), 503

            if resp.status_code != 200:
                return jsonify({"error": "Invalid or expired session."}), 401

            g.current_user = resp.json()["user"]
            g.auth_header = auth_header
            return fn(*args, **kwargs)

        return wrapper

    @app.route("/health", methods=["GET"])
    def health():
        return (
            jsonify({"status": "ok", "service": SERVICE_NAME, "version": app.config["APP_VERSION"]}),
            200,
        )

    @app.route("/ready", methods=["GET"])
    def ready():
        try:
            if check_db_ready():
                return (
                    jsonify({"status": "ready", "service": SERVICE_NAME, "version": app.config["APP_VERSION"]}),
                    200,
                )
        except Exception as exc:
            return jsonify({"status": "not_ready", "error": str(exc)}), 503
        return jsonify({"status": "not_ready"}), 503

    @app.route("/metrics", methods=["GET"])
    def metrics():
        return generate_latest(), 200, {"Content-Type": CONTENT_TYPE_LATEST}

    @app.route("/api/analytics/summary", methods=["GET"])
    @require_auth
    def summary():
        try:
            stats_resp = requests.get(
                f"{app.config['TASK_SERVICE_URL']}/api/tasks/stats",
                headers={"Authorization": g.auth_header},
                timeout=3,
            )
            INTERSERVICE_CALLS.labels(
                source=SERVICE_NAME,
                target="task-service",
                status=str(stats_resp.status_code),
            ).inc()
        except requests.RequestException as exc:
            INTERSERVICE_CALLS.labels(
                source=SERVICE_NAME,
                target="task-service",
                status="error",
            ).inc()
            return jsonify({"error": f"Task service unavailable: {exc}"}), 503

        if stats_resp.status_code != 200:
            return jsonify({"error": "Failed to fetch task statistics."}), 502

        result = compute_summary(stats_resp.json())
        save_snapshot = request.args.get("persist", "1") != "0"
        if save_snapshot:
            try:
                with get_connection() as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            INSERT INTO analytics_snapshots (user_id, total_tasks, completion_rate, workload_index)
                            VALUES (%s, %s, %s, %s);
                            """,
                            (
                                g.current_user["id"],
                                result["total_tasks"],
                                result["completion_rate"],
                                result["workload_index"],
                            ),
                        )
                    conn.commit()
            except Exception:
                pass

        ANALYTICS_COMPUTATIONS.labels(mode="summary").inc()
        result["version"] = app.config["APP_VERSION"]
        result["pod_hostname"] = os.environ.get("HOSTNAME", "local")
        return jsonify(result), 200

    @app.route("/api/analytics/history", methods=["GET"])
    @require_auth
    def history():
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT id, total_tasks, completion_rate, workload_index, created_at
                    FROM analytics_snapshots
                    WHERE user_id = %s
                    ORDER BY id DESC
                    LIMIT 10;
                    """,
                    (g.current_user["id"],),
                )
                rows = cur.fetchall()
        snapshots = [
            {
                "id": r["id"],
                "total_tasks": r["total_tasks"],
                "completion_rate": r["completion_rate"],
                "workload_index": r["workload_index"],
                "created_at": r["created_at"].isoformat() if r.get("created_at") else None,
            }
            for r in rows
        ]
        return jsonify({"snapshots": snapshots, "version": app.config["APP_VERSION"]}), 200

    @app.route("/api/analytics/workload-score", methods=["GET"])
    def workload_score():
        # Lightweight public benchmark endpoint used by Locust/HPA load scripts
        # to observe CPU saturation and automatic pod autoscaling.
        iterations = request.args.get("iterations", "12000")
        try:
            iterations_int = int(iterations)
        except ValueError:
            return jsonify({"error": "iterations must be an integer."}), 400
        start = time.perf_counter()
        digest, applied = run_risk_digest(iterations_int, seed_text=request.args.get("seed", "taskpulse"))
        duration_ms = round((time.perf_counter() - start) * 1000.0, 2)
        ANALYTICS_COMPUTATIONS.labels(mode="workload_score").inc()
        return (
            jsonify(
                {
                    "digest": digest,
                    "iterations": applied,
                    "compute_ms": duration_ms,
                    "pod_hostname": os.environ.get("HOSTNAME", "local"),
                    "version": app.config["APP_VERSION"],
                }
            ),
            200,
        )

    return app


app = None
if os.environ.get("SKIP_DB_INIT") != "1":
    app = create_app(init_database=True)


if __name__ == "__main__":
    application = app or create_app(init_database=True)
    application.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5003")))
