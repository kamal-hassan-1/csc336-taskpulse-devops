import os
import sys
from unittest.mock import MagicMock, patch

os.environ["SKIP_DB_INIT"] = "1"
os.environ["JWT_SECRET"] = "test-secret"
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pytest
from werkzeug.security import generate_password_hash
import app as auth_app


class FakeCursor:
    def __init__(self, users):
        self.users = users
        self._one = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, query, params=None):
        q = " ".join(query.lower().split())
        if "select 1" in q:
            self._one = {"?column?": 1}
        elif "select count(*) as total_users" in q:
            self._one = {"total_users": len(self.users)}
        elif "select id from users where email = %s" in q:
            email = params[0]
            self._one = next((u for u in self.users if u["email"] == email), None)
        elif "insert into users" in q:
            name, email, pw_hash = params
            row = {
                "id": len(self.users) + 1,
                "name": name,
                "email": email,
                "password_hash": pw_hash,
                "role": "member",
                "created_at": None,
            }
            self.users.append(row)
            self._one = row
        elif "from users where email = %s" in q:
            email = params[0]
            self._one = next((u for u in self.users if u["email"] == email), None)
        elif "from users where id = %s" in q:
            uid = params[0]
            self._one = next((u for u in self.users if u["id"] == uid), None)

    def fetchone(self):
        return self._one


class FakeConn:
    def __init__(self, users):
        self.users = users

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def cursor(self):
        return FakeCursor(self.users)

    def commit(self):
        pass


@pytest.fixture
def client():
    users = [
        {
            "id": 1,
            "name": "Existing User",
            "email": "existing@taskpulse.local",
            "password_hash": generate_password_hash("secret123"),
            "role": "member",
            "created_at": None,
        }
    ]
    app = auth_app.create_app(init_database=False)
    app.config["TESTING"] = True
    with patch("db.get_connection", side_effect=lambda: FakeConn(users)):
        with patch("db.check_db_ready", return_value=True):
            yield app.test_client()


def test_health_and_ready(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.get_json()["service"] == "auth-service"
    assert client.get("/ready").status_code == 200


def test_metrics_exposed(client):
    res = client.get("/metrics")
    assert res.status_code == 200
    assert b"http_requests_total" in res.data


def test_register_and_verify_flow(client):
    res = client.post(
        "/api/auth/register",
        json={"name": "Ayesha Khan", "email": "ayesha@taskpulse.local", "password": "password123"},
    )
    assert res.status_code == 201
    token = res.get_json()["token"]
    verify = client.get("/api/auth/verify", headers={"Authorization": f"Bearer {token}"})
    assert verify.status_code == 200
    assert verify.get_json()["valid"] is True
    assert verify.get_json()["user"]["email"] == "ayesha@taskpulse.local"


def test_register_duplicate_and_validation(client):
    bad = client.post("/api/auth/register", json={"name": "A", "email": "bad", "password": "123"})
    assert bad.status_code == 400
    dup = client.post(
        "/api/auth/register",
        json={"name": "Dup", "email": "existing@taskpulse.local", "password": "password123"},
    )
    assert dup.status_code == 409


def test_login_success_and_failure(client):
    ok = client.post(
        "/api/auth/login",
        json={"email": "existing@taskpulse.local", "password": "secret123"},
    )
    assert ok.status_code == 200
    assert "token" in ok.get_json()

    fail = client.post(
        "/api/auth/login",
        json={"email": "existing@taskpulse.local", "password": "wrongpassword"},
    )
    assert fail.status_code == 401


def test_verify_missing_token_returns_401(client):
    res = client.get("/api/auth/verify")
    assert res.status_code == 401
