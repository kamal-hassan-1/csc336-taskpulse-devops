import datetime
import os
import re
import time

import jwt
from flask import Flask, g, jsonify, request
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from werkzeug.security import check_password_hash, generate_password_hash

import db

SERVICE_NAME = "auth-service"
APP_VERSION = os.environ.get("APP_VERSION", "1.0.0")
JWT_SECRET = os.environ.get("JWT_SECRET", "taskpulse-dev-secret-change-in-prod")
JWT_ALGO = "HS256"
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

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
USERS_REGISTERED = Counter(
    "taskpulse_users_registered_total",
    "Total number of users registered",
)
LOGIN_ATTEMPTS = Counter(
    "taskpulse_login_attempts_total",
    "Total login attempts by outcome",
    ["outcome"],
)
APP_INFO = Gauge(
    "app_info",
    "Application version info",
    ["service", "version"],
)
APP_INFO.labels(service=SERVICE_NAME, version=APP_VERSION).set(1)


def create_app(init_database=True):
    app = Flask(__name__)
    app.config["JWT_SECRET"] = JWT_SECRET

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
        response.headers["X-App-Version"] = APP_VERSION
        return response

    def issue_token(user_row):
        now = datetime.datetime.now(datetime.timezone.utc)
        payload = {
            "sub": str(user_row["id"]),
            "name": user_row["name"],
            "email": user_row["email"],
            "role": user_row["role"],
            "iat": now,
            "exp": now + datetime.timedelta(hours=24),
        }
        return jwt.encode(payload, app.config["JWT_SECRET"], algorithm=JWT_ALGO)

    def decode_bearer_token():
        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            return None, "Missing or invalid Authorization header"
        token = auth_header.split(" ", 1)[1].strip()
        if not token:
            return None, "Empty token"
        try:
            payload = jwt.decode(token, app.config["JWT_SECRET"], algorithms=[JWT_ALGO])
            return payload, None
        except jwt.ExpiredSignatureError:
            return None, "Token expired"
        except jwt.InvalidTokenError:
            return None, "Invalid token"

    @app.route("/health", methods=["GET"])
    def health():
        return jsonify({"status": "ok", "service": SERVICE_NAME, "version": APP_VERSION}), 200

    @app.route("/ready", methods=["GET"])
    def ready():
        try:
            if db.check_db_ready():
                return jsonify({"status": "ready", "service": SERVICE_NAME, "version": APP_VERSION}), 200
        except Exception as exc:
            return jsonify({"status": "not_ready", "error": str(exc)}), 503
        return jsonify({"status": "not_ready"}), 503

    @app.route("/metrics", methods=["GET"])
    def metrics():
        return generate_latest(), 200, {"Content-Type": CONTENT_TYPE_LATEST}

    @app.route("/api/auth/register", methods=["POST"])
    def register():
        data = request.get_json(silent=True) or {}
        name = (data.get("name") or "").strip()
        email = (data.get("email") or "").strip().lower()
        password = data.get("password") or ""

        if not name or len(name) < 2:
            return jsonify({"error": "Name must be at least 2 characters."}), 400
        if not EMAIL_RE.match(email):
            return jsonify({"error": "Please enter a valid email address."}), 400
        if len(password) < 6:
            return jsonify({"error": "Password must be at least 6 characters."}), 400

        password_hash = generate_password_hash(password)
        try:
            with db.get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT id FROM users WHERE email = %s;", (email,))
                    if cur.fetchone():
                        return jsonify({"error": "An account with this email already exists."}), 409
                    cur.execute(
                        """
                        INSERT INTO users (name, email, password_hash, role)
                        VALUES (%s, %s, %s, 'member')
                        RETURNING id, name, email, role, created_at;
                        """,
                        (name, email, password_hash),
                    )
                    user = cur.fetchone()
                conn.commit()
        except Exception as exc:
            return jsonify({"error": f"Database error: {exc}"}), 500

        USERS_REGISTERED.inc()
        token = issue_token(user)
        return jsonify(
            {
                "token": token,
                "user": {
                    "id": user["id"],
                    "name": user["name"],
                    "email": user["email"],
                    "role": user["role"],
                },
                "version": APP_VERSION,
            }
        ), 201

    @app.route("/api/auth/login", methods=["POST"])
    def login():
        data = request.get_json(silent=True) or {}
        email = (data.get("email") or "").strip().lower()
        password = data.get("password") or ""

        if not email or not password:
            LOGIN_ATTEMPTS.labels(outcome="invalid_input").inc()
            return jsonify({"error": "Email and password are required."}), 400

        with db.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT id, name, email, password_hash, role FROM users WHERE email = %s;",
                    (email,),
                )
                user = cur.fetchone()

        if not user or not check_password_hash(user["password_hash"], password):
            LOGIN_ATTEMPTS.labels(outcome="failure").inc()
            return jsonify({"error": "Invalid email or password."}), 401

        LOGIN_ATTEMPTS.labels(outcome="success").inc()
        token = issue_token(user)
        return jsonify(
            {
                "token": token,
                "user": {
                    "id": user["id"],
                    "name": user["name"],
                    "email": user["email"],
                    "role": user["role"],
                },
                "version": APP_VERSION,
            }
        ), 200

    @app.route("/api/auth/verify", methods=["GET", "POST"])
    def verify():
        payload, err = decode_bearer_token()
        if err:
            return jsonify({"valid": False, "error": err}), 401
        return jsonify(
            {
                "valid": True,
                "user": {
                    "id": int(payload["sub"]),
                    "name": payload["name"],
                    "email": payload["email"],
                    "role": payload.get("role", "member"),
                },
                "version": APP_VERSION,
            }
        ), 200

    @app.route("/api/auth/me", methods=["GET"])
    def me():
        payload, err = decode_bearer_token()
        if err:
            return jsonify({"error": err}), 401
        with db.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT id, name, email, role, created_at FROM users WHERE id = %s;",
                    (int(payload["sub"]),),
                )
                user = cur.fetchone()
        if not user:
            return jsonify({"error": "User not found."}), 404
        return jsonify(
            {
                "user": {
                    "id": user["id"],
                    "name": user["name"],
                    "email": user["email"],
                    "role": user["role"],
                    "created_at": user["created_at"].isoformat() if user["created_at"] else None,
                },
                "version": APP_VERSION,
            }
        ), 200

    @app.route("/api/auth/stats", methods=["GET"])
    def auth_stats():
        with db.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) AS total_users FROM users;")
                row = cur.fetchone()
        return jsonify({"total_users": row["total_users"], "version": APP_VERSION}), 200

    return app


app = None
if os.environ.get("SKIP_DB_INIT") != "1":
    app = create_app(init_database=True)


if __name__ == "__main__":
    application = app or create_app(init_database=True)
    application.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5001")))
