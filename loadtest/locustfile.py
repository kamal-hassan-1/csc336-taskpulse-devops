import random
import uuid
from locust import HttpUser, between, task


class TaskPulseUser(HttpUser):
    wait_time = between(0.1, 0.4)

    def on_start(self):
        self.email = f"load_{uuid.uuid4().hex[:10]}@taskpulse.local"
        self.password = "LoadTest123!"
        self.token = None
        resp = self.client.post(
            "/api/auth/register",
            json={"name": "Load Tester", "email": self.email, "password": self.password},
            name="/api/auth/register",
        )
        if resp.status_code in (200, 201):
            self.token = resp.json().get("token")
            self.headers = {"Authorization": f"Bearer {self.token}"}
        else:
            self.headers = {}

    @task(4)
    def compute_workload_score(self):
        iters = random.choice([18000, 22000, 26000])
        self.client.get(
            f"/api/analytics/workload-score?iterations={iters}&seed=locust",
            name="/api/analytics/workload-score",
        )

    @task(2)
    def list_tasks_and_summary(self):
        if not self.token:
            return
        self.client.get("/api/tasks", headers=self.headers, name="/api/tasks [GET]")
        self.client.get("/api/analytics/summary?persist=0", headers=self.headers, name="/api/analytics/summary")

    @task(1)
    def create_and_complete_task(self):
        if not self.token:
            return
        prio = random.choice(["low", "medium", "high"])
        res = self.client.post(
            "/api/tasks",
            headers=self.headers,
            json={"title": f"Load Task {random.randint(1, 9999)}", "priority": prio},
            name="/api/tasks [POST]",
        )
        if res.status_code == 201:
            tid = res.json()["task"]["id"]
            self.client.delete(f"/api/tasks/{tid}", headers=self.headers, name="/api/tasks/:id [DELETE]")
