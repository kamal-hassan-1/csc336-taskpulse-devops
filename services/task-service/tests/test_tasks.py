import os
import sys
from unittest.mock import MagicMock, patch

os.environ["SKIP_DB_INIT"] = "1"
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pytest
import app as task_app


class FakeCursor:
    def __init__(self, store):
        self.store = store
        self._one = None
        self._all = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, query, params=None):
        q = " ".join(query.lower().split())
        if "select 1" in q:
            self._one = {"?column?": 1}
        elif "insert into tasks" in q:
            user_id, owner_name, title, description, status, priority, due_date = params
            row = {
                "id": len(self.store["rows"]) + 1,
                "user_id": user_id,
                "owner_name": owner_name,
                "title": title,
                "description": description,
                "status": status,
                "priority": priority,
                "due_date": due_date,
                "created_at": None,
                "updated_at": None,
            }
            self.store["rows"].append(row)
            self._one = row
        elif "select * from tasks where id = %s and user_id = %s" in q:
            tid, uid = params
            self._one = next((r for r in self.store["rows"] if r["id"] == tid and r["user_id"] == uid), None)
        elif "update tasks set" in q:
            title, description, status, priority, due_date, tid, uid = params
            row = next((r for r in self.store["rows"] if r["id"] == tid and r["user_id"] == uid), None)
            if row:
                row.update(
                    {
                        "title": title,
                        "description": description,
                        "status": status,
                        "priority": priority,
                        "due_date": due_date,
                    }
                )
            self._one = row
        elif "delete from tasks" in q:
            tid, uid = params
            row = next((r for r in self.store["rows"] if r["id"] == tid and r["user_id"] == uid), None)
            if row:
                self.store["rows"].remove(row)
                self._one = {"id": tid}
            else:
                self._one = None
        elif "filter (where status = 'todo')" in q:
            uid = params[0]
            mine = [r for r in self.store["rows"] if r["user_id"] == uid]
            self._one = {
                "total": len(mine),
                "todo": sum(1 for r in mine if r["status"] == "todo"),
                "in_progress": sum(1 for r in mine if r["status"] == "in_progress"),
                "done": sum(1 for r in mine if r["status"] == "done"),
                "high_priority": sum(1 for r in mine if r["priority"] == "high"),
                "medium_priority": sum(1 for r in mine if r["priority"] == "medium"),
                "low_priority": sum(1 for r in mine if r["priority"] == "low"),
            }
        elif "from tasks where" in q:
            uid = params[0]
            self._all = [r for r in reversed(self.store["rows"]) if r["user_id"] == uid]

    def fetchone(self):
        return self._one

    def fetchall(self):
        return self._all


class FakeConn:
    def __init__(self, store):
        self.store = store

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def cursor(self):
        return FakeCursor(self.store)

    def commit(self):
        pass


def _mock_auth_ok(*args, **kwargs):
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = {
        "valid": True,
        "user": {"id": 42, "name": "Dev Tester", "email": "dev@taskpulse.local", "role": "member"},
    }
    return resp


@pytest.fixture
def client():
    store = {"rows": []}
    app = task_app.create_app(init_database=False)
    app.config["TESTING"] = True
    with patch("db.get_connection", side_effect=lambda: FakeConn(store)):
        with patch("db.check_db_ready", return_value=True):
            with patch("requests.get", side_effect=_mock_auth_ok):
                yield app.test_client()


def test_health_and_metrics(client):
    assert client.get("/health").status_code == 200
    assert client.get("/ready").status_code == 200
    assert b"http_requests_total" in client.get("/metrics").data


def test_requires_auth_header(client):
    assert client.get("/api/tasks").status_code == 401


def test_full_crud_and_stats(client):
    headers = {"Authorization": "Bearer valid-token"}
    create = client.post(
        "/api/tasks",
        headers=headers,
        json={"title": "Configure Prometheus", "description": "Add ServiceMonitor", "priority": "high"},
    )
    assert create.status_code == 201
    task_id = create.get_json()["task"]["id"]

    listing = client.get("/api/tasks", headers=headers)
    assert listing.status_code == 200
    assert listing.get_json()["count"] == 1

    update = client.put(
        f"/api/tasks/{task_id}",
        headers=headers,
        json={"status": "done"},
    )
    assert update.status_code == 200
    assert update.get_json()["task"]["status"] == "done"

    stats = client.get("/api/tasks/stats", headers=headers)
    assert stats.status_code == 200
    assert stats.get_json()["by_status"]["done"] == 1
    assert stats.get_json()["by_priority"]["high"] == 1

    delete = client.delete(f"/api/tasks/{task_id}", headers=headers)
    assert delete.status_code == 200
    assert client.get("/api/tasks", headers=headers).get_json()["count"] == 0


def test_validation_rejects_bad_task(client):
    headers = {"Authorization": "Bearer valid-token"}
    bad_title = client.post("/api/tasks", headers=headers, json={"title": "X"})
    assert bad_title.status_code == 400
    bad_priority = client.post("/api/tasks", headers=headers, json={"title": "Valid", "priority": "urgent"})
    assert bad_priority.status_code == 400


def test_v2_serialization_adds_sla_weight():
    row = {
        "id": 1,
        "user_id": 1,
        "owner_name": "Alice",
        "title": "Test",
        "description": "",
        "status": "todo",
        "priority": "high",
        "due_date": "",
        "created_at": None,
        "updated_at": None,
    }
    v1 = task_app.serialize_task(row, "1.0.0")
    v2 = task_app.serialize_task(row, "2.0.0")
    assert "sla_weight" not in v1
    assert v2["sla_weight"] == 3
    assert v2["release_channel"] == "canary-v2"
