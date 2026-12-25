import os
import time
import uuid

import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select, WebDriverWait

SCREENSHOT_DIR = os.environ.get(
    "SCREENSHOT_DIR",
    os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "reports", "screenshots")),
)


def _unique_email():
    return f"e2e_{uuid.uuid4().hex[:8]}@taskpulse.local"


def _register_and_enter(driver, base_url, name="Test Engineer", password="Password123!"):
    email = _unique_email()
    driver.get(base_url)
    wait = WebDriverWait(driver, 10)
    wait.until(EC.element_to_be_clickable((By.ID, "tab-register"))).click()
    wait.until(EC.visibility_of_element_located((By.ID, "reg-name"))).send_keys(name)
    driver.find_element(By.ID, "reg-email").send_keys(email)
    driver.find_element(By.ID, "reg-password").send_keys(password)
    driver.find_element(By.ID, "btn-register-submit").click()
    wait.until(EC.visibility_of_element_located((By.ID, "workspace-view")))
    return email, password


def test_01_auth_page_renders_and_password_toggle(driver, base_url):
    driver.get(base_url)
    wait = WebDriverWait(driver, 10)
    heading = wait.until(EC.visibility_of_element_located((By.ID, "auth-heading")))
    assert "microservices" in heading.text.lower()

    pw_input = driver.find_element(By.ID, "login-password")
    toggle_btn = driver.find_element(By.ID, "toggle-login-pw")
    assert pw_input.get_attribute("type") == "password"
    toggle_btn.click()
    assert pw_input.get_attribute("type") == "text"
    assert toggle_btn.get_attribute("aria-pressed") == "true"


def test_02_invalid_login_shows_error_alert(driver, base_url):
    driver.get(base_url)
    wait = WebDriverWait(driver, 10)
    wait.until(EC.visibility_of_element_located((By.ID, "login-email"))).send_keys("nobody@taskpulse.local")
    driver.find_element(By.ID, "login-password").send_keys("wrongpass123")
    driver.find_element(By.ID, "btn-login-submit").click()
    alert = wait.until(EC.visibility_of_element_located((By.ID, "auth-error")))
    assert "invalid" in alert.text.lower()


def test_03_full_task_lifecycle_and_analytics_sync(driver, base_url):
    wait = WebDriverWait(driver, 12)
    email, password = _register_and_enter(driver, base_url, name="Ayesha QA")

    # Initially empty workspace
    wait.until(EC.visibility_of_element_located((By.ID, "empty-state")))
    assert driver.find_element(By.ID, "metric-total").text.strip() == "0"

    # Create high-priority task via native dialog
    driver.find_element(By.ID, "btn-new-task").click()
    wait.until(EC.visibility_of_element_located((By.ID, "task-title"))).send_keys("Deploy Prometheus Stack")
    driver.find_element(By.ID, "task-description").send_keys("Configure scraping and Grafana dashboards")
    Select(driver.find_element(By.ID, "task-priority")).select_by_value("high")
    driver.find_element(By.ID, "task-due").send_keys("2026-12-30")
    driver.find_element(By.ID, "btn-save-task").click()

    wait.until(EC.text_to_be_present_in_element((By.ID, "tasks-tbody"), "Deploy Prometheus Stack"))
    wait.until(lambda d: d.find_element(By.ID, "metric-total").text.strip() == "1")

    # Complete task and verify analytics completion rate updates to 100%
    complete_btn = driver.find_element(By.CSS_SELECTOR, "#tasks-tbody button.btn-secondary")
    complete_btn.click()
    wait.until(lambda d: d.find_element(By.ID, "metric-rate").text.strip() == "100%")

    # Create a second task and filter by priority=low
    driver.find_element(By.ID, "btn-new-task").click()
    wait.until(EC.visibility_of_element_located((By.ID, "task-title"))).send_keys("Archive old logs")
    Select(driver.find_element(By.ID, "task-priority")).select_by_value("low")
    driver.find_element(By.ID, "btn-save-task").click()
    wait.until(lambda d: d.find_element(By.ID, "metric-total").text.strip() == "2")

    Select(driver.find_element(By.ID, "filter-priority")).select_by_value("low")
    driver.find_element(By.ID, "btn-apply-filter").click()
    wait.until(lambda d: len(d.find_elements(By.CSS_SELECTOR, "#tasks-tbody tr")) == 1)
    assert "Archive old logs" in driver.find_element(By.ID, "tasks-tbody").text

    # Reset filter and delete task via confirmation dialog
    driver.find_element(By.ID, "btn-clear-filter").click()
    wait.until(lambda d: len(d.find_elements(By.CSS_SELECTOR, "#tasks-tbody tr")) == 2)

    delete_buttons = [
        b for b in driver.find_elements(By.CSS_SELECTOR, "#tasks-tbody button") if b.text.strip() == "Delete"
    ]
    delete_buttons[0].click()
    wait.until(EC.element_to_be_clickable((By.ID, "btn-confirm-delete"))).click()
    wait.until(lambda d: d.find_element(By.ID, "metric-total").text.strip() == "1")

    # Sign out and sign back in to confirm PostgreSQL persistence
    driver.find_element(By.ID, "btn-logout").click()
    wait.until(EC.visibility_of_element_located((By.ID, "auth-view")))
    driver.find_element(By.ID, "login-email").send_keys(email)
    driver.find_element(By.ID, "login-password").send_keys(password)
    driver.find_element(By.ID, "btn-login-submit").click()
    wait.until(EC.visibility_of_element_located((By.ID, "workspace-view")))
    wait.until(lambda d: d.find_element(By.ID, "metric-total").text.strip() == "1")


def test_04_edit_task_and_analytics_history(driver, base_url):
    wait = WebDriverWait(driver, 12)
    _register_and_enter(driver, base_url, name="Usman Dev")

    driver.find_element(By.ID, "btn-new-task").click()
    wait.until(EC.visibility_of_element_located((By.ID, "task-title"))).send_keys("Initial Task Title")
    driver.find_element(By.ID, "btn-save-task").click()
    wait.until(EC.text_to_be_present_in_element((By.ID, "tasks-tbody"), "Initial Task Title"))

    edit_btn = [b for b in driver.find_elements(By.CSS_SELECTOR, "#tasks-tbody button") if b.text.strip() == "Edit"][0]
    edit_btn.click()
    title_input = wait.until(EC.visibility_of_element_located((By.ID, "task-title")))
    title_input.clear()
    title_input.send_keys("Updated Task Title")
    Select(driver.find_element(By.ID, "task-status")).select_by_value("in_progress")
    driver.find_element(By.ID, "btn-save-task").click()
    wait.until(EC.text_to_be_present_in_element((By.ID, "tasks-tbody"), "Updated Task Title"))

    # Open PostgreSQL snapshot history panel
    driver.find_element(By.CSS_SELECTOR, "#history-panel summary").click()
    wait.until(lambda d: "#" in d.find_element(By.ID, "history-tbody").text)


@pytest.mark.skipif(os.environ.get("RUN_DEMO_FAILURE") != "1", reason="Only run when demonstrating failure screenshot capture")
def test_05_intentional_failure_demo(driver, base_url):
    driver.get(base_url)
    assert "NONEXISTENT_SENTINEL" in driver.title
