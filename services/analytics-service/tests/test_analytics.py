import os
import sys
from unittest.mock import MagicMock, patch

os.environ["SKIP_DB_INIT"] = "1"
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pytest
import app as analytics_app


def _mock_requests_get(url, *args, **kwargs):
    resp = MagicMock()
    resp.status_code = 200
    if "/api/auth/verify" in url:
        resp.json.return_value = {
            "valid": True,
            "user": {"id": 7, "name": "Bilal", "email": "bilal@taskpulse.local", "role": "member"},
        }
    elif "/api/tasks/stats" in url:
        resp.json.return_value = {
            "total": 10,
            "by_status": {"todo": 4, "in_progress": 2, "done": 4},
            "by_priority": {"high": 3, "medium": 5, "low": 2},
        }
    return resp


@pytest.fixture
def client():
    app = analytics_app.create_app(init_database=False)
    app.config["TESTING"] = True
    with patch("app.check_db_ready", return_value=True):
        with patch("app.requests.get", side_effect=_mock_requests_get):
            yield app.test_client()


def test_compute_summary_math():
    out = analytics_app.compute_summary(
        {
            "total": 4,
            "by_status": {"todo": 1, "in_progress": 1, "done": 2},
            "by_priority": {"high": 2, "medium": 1, "low": 1},
        }
    )
    assert out["completion_rate"] == 50.0
    assert out["total_tasks"] == 4
    assert out["pressure_level"] == "Moderate"


def test_compute_summary_empty():
    out = analytics_app.compute_summary({"total": 0, "by_status": {}, "by_priority": {}})
    assert out["completion_rate"] == 0.0
    assert out["workload_index"] == 0.0
    assert out["pressure_level"] == "Idle"


def test_summary_endpoint_integrates_services(client):
    res = client.get(
        "/api/analytics/summary?persist=0",
        headers={"Authorization": "Bearer valid-token"},
    )
    assert res.status_code == 200
    data = res.get_json()
    assert data["total_tasks"] == 10
    assert data["completion_rate"] == 40.0
    assert data["pressure_level"] == "High"


def test_summary_requires_auth(client):
    assert client.get("/api/analytics/summary").status_code == 401


def test_workload_score_and_metrics(client):
    res = client.get("/api/analytics/workload-score?iterations=1500&seed=unit")
    assert res.status_code == 200
    assert len(res.get_json()["digest"]) == 16
    assert res.get_json()["iterations"] == 1500

    bad = client.get("/api/analytics/workload-score?iterations=abc")
    assert bad.status_code == 400

    assert client.get("/health").status_code == 200
    assert client.get("/ready").status_code == 200
    assert b"taskpulse_analytics_computations_total" in client.get("/metrics").data
