#!/usr/bin/env python3
"""Capture screenshots of live TaskPulse UI, Prometheus targets, and Grafana dashboard."""
import os
import sys
import time
import uuid

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select, WebDriverWait

OUT_DIR = "docs/screenshots"
os.makedirs(OUT_DIR, exist_ok=True)


def make_driver(width=1440, height=920):
    opts = Options()
    opts.add_argument("--headless=new")
    opts.add_argument("--no-sandbox")
    opts.add_argument("--disable-dev-shm-usage")
    opts.add_argument("--disable-gpu")
    opts.add_argument(f"--window-size={width},{height}")
    d = webdriver.Chrome(options=opts)
    d.implicitly_wait(5)
    return d


def capture_app_ui(app_url):
    d = make_driver()
    try:
        d.get(app_url)
        wait = WebDriverWait(d, 10)
        wait.until(EC.visibility_of_element_located((By.ID, "auth-heading")))
        time.sleep(0.5)
        d.save_screenshot(os.path.join(OUT_DIR, "01_app_login.png"))

        # Register demo user and seed realistic DevOps project tasks
        email = f"demo_{uuid.uuid4().hex[:6]}@comsats.edu.pk"
        wait.until(EC.element_to_be_clickable((By.ID, "tab-register"))).click()
        d.find_element(By.ID, "reg-name").send_keys("Kamal Demo")
        d.find_element(By.ID, "reg-email").send_keys(email)
        d.find_element(By.ID, "reg-password").send_keys("TaskPulse123!")
        d.find_element(By.ID, "btn-register-submit").click()
        wait.until(EC.visibility_of_element_located((By.ID, "workspace-view")))

        seed_tasks = [
            ("Configure Jenkins GitHub Webhook", "Auto-trigger CI/CD on main branch pushes", "done", "high", "2026-12-20"),
            ("Write Kubernetes PV and PVC manifests", "Ensure PostgreSQL persists across pod restarts", "done", "high", "2026-12-21"),
            ("Tune HPA CPU autoscaling threshold", "Scale analytics-service from 1 to 4 replicas at 45%", "in_progress", "high", "2026-12-26"),
            ("Verify Prometheus scrape targets", "Confirm cAdvisor, kube-state-metrics, and app /metrics", "in_progress", "medium", "2026-12-27"),
            ("Execute Locust load comparison", "Compare p95 latency before and after HPA scaling", "todo", "low", "2026-12-28"),
        ]
        for title, desc, status, prio, due in seed_tasks:
            d.find_element(By.ID, "btn-new-task").click()
            wait.until(EC.visibility_of_element_located((By.ID, "task-title"))).send_keys(title)
            d.find_element(By.ID, "task-description").send_keys(desc)
            Select(d.find_element(By.ID, "task-status")).select_by_value(status)
            Select(d.find_element(By.ID, "task-priority")).select_by_value(prio)
            due_el = d.find_element(By.ID, "task-due")
            d.execute_script("arguments[0].value = arguments[1];", due_el, due)
            d.find_element(By.ID, "btn-save-task").click()
            wait.until(EC.text_to_be_present_in_element((By.ID, "tasks-tbody"), title))

        time.sleep(0.7)
        d.find_element(By.CSS_SELECTOR, "#history-panel summary").click()
        time.sleep(0.6)
        d.save_screenshot(os.path.join(OUT_DIR, "02_app_workspace.png"))
        print("Captured app UI screenshots.")
    finally:
        d.quit()


def capture_url(url, filename, wait_s=4, width=1440, height=1100):
    d = make_driver(width=width, height=height)
    try:
        d.get(url)
        time.sleep(wait_s)
        d.save_screenshot(os.path.join(OUT_DIR, filename))
        print(f"Captured {filename}")
    finally:
        d.quit()


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "all"
    app_url = os.environ.get("APP_BASE_URL", "http://127.0.0.1:30080")
    prom_url = os.environ.get("PROM_URL", "http://127.0.0.1:30090")
    graf_url = os.environ.get("GRAF_URL", "http://127.0.0.1:30030")

    if mode in ("all", "app"):
        capture_app_ui(app_url)
    if mode in ("all", "monitoring"):
        capture_url(f"{prom_url}/targets", "03_prometheus_targets.png", wait_s=4, width=1440, height=960)
        capture_url(
            f"{graf_url}/d/taskpulse-overview/taskpulse-microservices-and-kubernetes-overview?orgId=1&kiosk",
            "04_grafana_dashboard.png",
            wait_s=8,
            width=1440,
            height=1350,
        )
    if mode == "jenkins":
        j_url = os.environ.get("JENKINS_URL", "http://127.0.0.1:8088")
        capture_url(j_url, "05_jenkins_dashboard.png", wait_s=3, width=1440, height=920)
