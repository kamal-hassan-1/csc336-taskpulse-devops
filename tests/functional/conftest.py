import os
import datetime
import pytest
from selenium import webdriver
from selenium.webdriver.chrome.options import Options

SCREENSHOT_DIR = os.environ.get(
    "SCREENSHOT_DIR",
    os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "reports", "screenshots")),
)


@pytest.fixture(scope="session")
def base_url():
    return os.environ.get("APP_BASE_URL", "http://127.0.0.1:18080").rstrip("/")


@pytest.fixture
def driver(request):
    os.makedirs(SCREENSHOT_DIR, exist_ok=True)
    options = Options()
    options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-gpu")
    options.add_argument("--window-size=1440,960")

    chrome_bin = os.environ.get("CHROME_BIN")
    if chrome_bin:
        options.binary_location = chrome_bin

    browser = webdriver.Chrome(options=options)
    browser.implicitly_wait(5)
    yield browser

    # Attach screenshot capture if test failed
    rep_call = getattr(request.node, "rep_call", None)
    if rep_call and rep_call.failed:
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_name = request.node.name.replace("/", "_").replace("::", "_")
        path = os.path.join(SCREENSHOT_DIR, f"FAIL_{safe_name}_{ts}.png")
        try:
            browser.save_screenshot(path)
            print(f"\n[FAILURE SCREENSHOT] Saved to {path}")
        except Exception as exc:
            print(f"\n[FAILURE SCREENSHOT ERROR] {exc}")

    browser.quit()


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    setattr(item, f"rep_{rep.when}", rep)
    if rep.when == "call" and rep.failed:
        extra = getattr(rep, "extra", [])
        # Link latest matching failure screenshot if pytest-html is active
        if os.path.isdir(SCREENSHOT_DIR):
            safe_name = item.name.replace("/", "_").replace("::", "_")
            matches = sorted(f for f in os.listdir(SCREENSHOT_DIR) if f.startswith(f"FAIL_{safe_name}_"))
            if matches:
                try:
                    import pytest_html
                    extra.append(pytest_html.extras.image(os.path.join(SCREENSHOT_DIR, matches[-1])))
                    rep.extra = extra
                except Exception:
                    pass
