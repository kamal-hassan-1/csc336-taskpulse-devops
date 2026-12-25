import os
import time
from functools import wraps

import requests
from flask import Flask, g, jsonify, request
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

import db

SERVICE_NAME = "task-service"
APP_VERSION = os.environ.get("APP_VERSION", "1.0.0")
AUTH_SERVICE_URL = os.environ.get("AUTH_SERVICE_URL", "http://auth-service:5001").rstrip("/")
VALID_STATUSES = {"todo", "in_progress", "done"}
VALID_PRIORITIES = {"low", "medium", "high"}
SLA_WEIGHTS = {"high": 3, "medium": 2, "low": 1}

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
TASKS_CREATED = Counter(
    "taskpulse_tasks_created_total",
    "Total tasks created",
    ["priority"],
)
TASKS_COMPLETED = Counter(
    "taskpulse_tasks_completed_total",
    "Total tasks marked done",
)
TASKS_DELETED = Counter(
    "taskpulse_tasks_deleted_total",
    "Total tasks deleted",
)
APP_INFO = Gauge(
    "app_info",
    "Application version info",
    ["service", "version"],
)
APP_INFO.labels(service=SERVICE_NAME, version=APP_VERSION).set(1)


def serialize_task(row, app_version):
    item = {
        "id": row["id"],
        "user_id": row["user_id"],
        "owner_name": row.get("owner_name", ""),
        "title": row["title"],
        "description": row.get("description", ""),
        "status": row["status"],
        "priority": row["priority"],
        "due_date": row.get("due_date") or "",
        "created_at": row["created_at"].isoformat() if row.get("created_at") else None,
        "updated_at": row["updated_at"].isoformat() if row.get("updated_at") else None,
    }
    if app_version.startswith("2."):
        item["sla_weight"] = SLA_WEIGHTS.get(row["priority"], 1)
        item["release_channel"] = "canary-v2"
    return item


def create_app(init_database=True):
    app = Flask(__name__)
    app.config["AUTH_SERVICE_URL"] = AUTH_SERVICE_URL
    app.config["APP_VERSION"] = APP_VERSION

    if init_database:
        db.init_db()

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
            return fn(*args, **kwargs)

        return wrapper

    @app.route("/health", methods=["GET"])
    def health():
        return (
            jsonify(
                {
                    "status": "ok",
                    "service": SERVICE_NAME,
                    "version": app.config["APP_VERSION"],
                }
            ),
            200,
        )

    @app.route("/ready", methods=["GET"])
    def ready():
        try:
            if db.check_db_ready():
                return (
                    jsonify(
                        {
                            "status": "ready",
                            "service": SERVICE_NAME,
                            "version": app.config["APP_VERSION"],
                        }
                    ),
                    200,
                )
        except Exception as exc:
            return jsonify({"status": "not_ready", "error": str(exc)}), 503
        return jsonify({"status": "not_ready"}), 503

    @app.route("/metrics", methods=["GET"])
    def metrics():
        return generate_latest(), 200, {"Content-Type": CONTENT_TYPE_LATEST}

    @app.route("/api/tasks", methods=["GET"])
    @require_auth
    def list_tasks():
        status_filter = (request.args.get("status") or "").strip().lower()
        priority_filter = (request.args.get("priority") or "").strip().lower()
        search_q = (request.args.get("q") or "").strip().lower()

        clauses = ["user_id = %s"]
        params = [g.current_user["id"]]

        if status_filter in VALID_STATUSES:
            clauses.append("status = %s")
            params.append(status_filter)
        if priority_filter in VALID_PRIORITIES:
            clauses.append("priority = %s")
            params.append(priority_filter)
        if search_q:
            clauses.append("(LOWER(title) LIKE %s OR LOWER(description) LIKE %s)")
            like = f"%{search_q}%"
            params.extend([like, like])

        where_sql = " AND ".join(clauses)
        with db.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"""
                    SELECT id, user_id, owner_name, title, description, status, priority, due_date, created_at, updated_at
                    FROM tasks
                    WHERE {where_sql}
                    ORDER BY id DESC;
                    """,
                    tuple(params),
                )
                rows = cur.fetchall()

        tasks = [serialize_task(r, app.config["APP_VERSION"]) for r in rows]
        return jsonify({"tasks": tasks, "count": len(tasks), "version": app.config["APP_VERSION"]}), 200

    @app.route("/api/tasks", methods=["POST"])
    @require_auth
    def create_task():
        data = request.get_json(silent=True) or {}
        title = (data.get("title") or "").strip()
        description = (data.get("description") or "").strip()
        status = (data.get("status") or "todo").strip().lower()
        priority = (data.get("priority") or "medium").strip().lower()
        due_date = (data.get("due_date") or "").strip()

        if not title or len(title) < 2:
            return jsonify({"error": "Task title must be at least 2 characters."}), 400
        if len(title) > 200:
            return jsonify({"error": "Task title must be 200 characters or fewer."}), 400
        if status not in VALID_STATUSES:
            return jsonify({"error": f"Status must be one of: {', '.join(sorted(VALID_STATUSES))}."}), 400
        if priority not in VALID_PRIORITIES:
            return jsonify({"error": f"Priority must be one of: {', '.join(sorted(VALID_PRIORITIES))}."}), 400

        with db.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO tasks (user_id, owner_name, title, description, status, priority, due_date)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    RETURNING id, user_id, owner_name, title, description, status, priority, due_date, created_at, updated_at;
                    """,
                    (
                        g.current_user["id"],
                        g.current_user["name"],
                        title,
                        description,
                        status,
                        priority,
                        due_date,
                    ),
                )
                row = cur.fetchone()
            conn.commit()

        TASKS_CREATED.labels(priority=priority).inc()
        if status == "done":
            TASKS_COMPLETED.inc()
        return jsonify({"task": serialize_task(row, app.config["APP_VERSION"]), "version": app.config["APP_VERSION"]}), 201

    @app.route("/api/tasks/<int:task_id>", methods=["PUT", "PATCH"])
    @require_auth
    def update_task(task_id):
        data = request.get_json(silent=True) or {}
        with db.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT * FROM tasks WHERE id = %s AND user_id = %s;",
                    (task_id, g.current_user["id"]),
                )
                existing = cur.fetchone()
                if not existing:
                    return jsonify({"error": "Task not found."}), 404

                title = (data.get("title", existing["title"]) or "").strip()
                description = (data.get("description", existing["description"]) or "").strip()
                status = (data.get("status", existing["status"]) or "").strip().lower()
                priority = (data.get("priority", existing["priority"]) or "").strip().lower()
                due_date = (data.get("due_date", existing["due_date"]) or "").strip()

                if not title or len(title) < 2:
                    return jsonify({"error": "Task title must be at least 2 characters."}), 400
                if status not in VALID_STATUSES:
                    return jsonify({"error": "Invalid task status."}), 400
                if priority not in VALID_PRIORITIES:
                    return jsonify({"error": "Invalid task priority."}), 400

                cur.execute(
                    """
                    UPDATE tasks
                    SET title = %s, description = %s, status = %s, priority = %s, due_date = %s,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE id = %s AND user_id = %s
                    RETURNING id, user_id, owner_name, title, description, status, priority, due_date, created_at, updated_at;
                    """,
                    (title, description, status, priority, due_date, task_id, g.current_user["id"]),
                )
                updated = cur.fetchone()
            conn.commit()

        if existing["status"] != "done" and status == "done":
            TASKS_COMPLETED.inc()
        return jsonify({"task": serialize_task(updated, app.config["APP_VERSION"]), "version": app.config["APP_VERSION"]}), 200

    @app.route("/api/tasks/<int:task_id>", methods=["DELETE"])
    @require_auth
    def delete_task(task_id):
        with db.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "DELETE FROM tasks WHERE id = %s AND user_id = %s RETURNING id;",
                    (task_id, g.current_user["id"]),
                )
                deleted = cur.fetchone()
            conn.commit()

        if not deleted:
            return jsonify({"error": "Task not found."}), 404
        TASKS_DELETED.inc()
        return jsonify({"deleted": True, "id": task_id, "version": app.config["APP_VERSION"]}), 200

    @app.route("/api/tasks/stats", methods=["GET"])
    @require_auth
    def task_stats():
        with db.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT
                        COUNT(*) AS total,
                        COUNT(*) FILTER (WHERE status = 'todo') AS todo,
                        COUNT(*) FILTER (WHERE status = 'in_progress') AS in_progress,
                        COUNT(*) FILTER (WHERE status = 'done') AS done,
                        COUNT(*) FILTER (WHERE priority = 'high') AS high_priority,
                        COUNT(*) FILTER (WHERE priority = 'medium') AS medium_priority,
                        COUNT(*) FILTER (WHERE priority = 'low') AS low_priority
                    FROM tasks
                    WHERE user_id = %s;
                    """,
                    (g.current_user["id"],),
                )
                row = cur.fetchone()
        return (
            jsonify(
                {
                    "user_id": g.current_user["id"],
                    "total": int(row["total"]),
                    "by_status": {
                        "todo": int(row["todo"]),
                        "in_progress": int(row["in_progress"]),
                        "done": int(row["done"]),
                    },
                    "by_priority": {
                        "high": int(row["high_priority"]),
                        "medium": int(row["medium_priority"]),
                        "low": int(row["low_priority"]),
                    },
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
    application.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5002")))
