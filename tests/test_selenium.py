"""Selenium end-to-end tests for the Student Task Tracker (3-tier version).

They drive a real Chrome browser against the running app (frontend -> backend -> database).

Usage:
    pip install -r tests/requirements.txt
    pytest tests/test_selenium.py -v                                   # http://localhost:8080
    $env:APP_URL="http://192.168.1.15:30080"; pytest tests/test_selenium.py -v   # another URL (PowerShell)
    $env:HEADLESS="1"; pytest tests/test_selenium.py -v                # no visible window (used in CI)

The tests run in order and share one browser. They create one uniquely named task and
delete it at the end, so existing data is left alone.
"""
import json
import os
import time

import pytest
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select, WebDriverWait

BASE_URL = os.environ.get("APP_URL", "http://localhost:8080").rstrip("/")
TITLE = f"Selenium task {int(time.time())}"
EDITED = TITLE + " (edited)"


# ---------------------------------------------------------------- fixtures / helpers
@pytest.fixture(scope="module")
def driver():
    options = webdriver.ChromeOptions()
    if os.environ.get("HEADLESS") == "1":
        options.add_argument("--headless=new")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--window-size=1200,1000")
    drv = webdriver.Chrome(options=options)  # Selenium Manager downloads chromedriver automatically
    yield drv
    drv.quit()


@pytest.fixture(scope="module")
def wait(driver):
    return WebDriverWait(driver, 10)


def task_xpath(title, extra_class=None):
    cls = f"[contains(concat(' ', @class, ' '), ' {extra_class} ')]" if extra_class else ""
    return (f"//ul[@id='task-list']/li[contains(@class,'task')]{cls}"
            f"[.//span[contains(@class,'task-title') and normalize-space()='{title}']]")


def find_task(wait, title, extra_class=None):
    return wait.until(EC.presence_of_element_located((By.XPATH, task_xpath(title, extra_class))))


def read_json(driver, path):
    """Open an API URL in the browser and parse the JSON shown on the page."""
    driver.get(BASE_URL + path)
    return json.loads(driver.find_element(By.TAG_NAME, "body").text)


def open_home(driver, wait):
    driver.get(BASE_URL)
    wait.until(lambda d: "shown" in d.find_element(By.ID, "task-count").text
               or "No tasks" in d.find_element(By.ID, "task-count").text)


# ---------------------------------------------------------------- tests
def test_01_homepage_loads(driver, wait):
    """The homepage opens with the right title, heading and form."""
    open_home(driver, wait)
    assert driver.title == "Student Task Tracker"
    assert driver.find_element(By.ID, "app-title").text == "Student Task Tracker"
    assert driver.find_element(By.ID, "task-form").is_displayed()


def test_02_frontend_reaches_backend_and_database(driver, wait):
    """The status badge (filled from GET /api/health) says the API and the DB are up."""
    open_home(driver, wait)
    badge = wait.until(EC.text_to_be_present_in_element((By.ID, "api-status"), "API online"))
    assert badge
    assert "DB connected" in driver.find_element(By.ID, "api-status").text


def test_03_api_response_matches_page(driver, wait):
    """GET /api/stats returns JSON, and the stats cards on the page show the same numbers."""
    stats = read_json(driver, "/api/stats")
    assert {"total", "active", "done", "overdue"} <= stats.keys()
    open_home(driver, wait)
    wait.until(EC.text_to_be_present_in_element((By.ID, "stat-total"), str(stats["total"])))
    assert driver.find_element(By.ID, "stat-active").text == str(stats["active"])
    assert driver.find_element(By.ID, "stat-done").text == str(stats["done"])


def test_04_empty_title_is_blocked(driver, wait):
    """Submitting the form with no title is stopped by validation, so nothing is added."""
    open_home(driver, wait)
    before = driver.find_element(By.ID, "stat-total").text
    driver.find_element(By.ID, "add-task-btn").click()
    message = driver.find_element(By.ID, "task-title").get_attribute("validationMessage")
    assert message, "browser should show a 'please fill in this field' message"
    time.sleep(1)
    assert driver.find_element(By.ID, "stat-total").text == before


def test_05_add_task_through_form(driver, wait):
    """Fill in the form (title, priority, category, due date) and the task appears in the list."""
    open_home(driver, wait)
    before = int(driver.find_element(By.ID, "stat-total").text)
    driver.find_element(By.ID, "task-title").send_keys(TITLE)
    Select(driver.find_element(By.ID, "task-priority")).select_by_visible_text("High")
    Select(driver.find_element(By.ID, "task-category")).select_by_visible_text("Exam")
    driver.execute_script("document.getElementById('task-due').value = '2030-06-30'")
    driver.find_element(By.ID, "add-task-btn").click()

    task = find_task(wait, TITLE)
    assert task.find_element(By.CSS_SELECTOR, ".badge.priority").text == "High"
    assert task.find_element(By.CSS_SELECTOR, ".badge.category").text == "Exam"
    wait.until(EC.text_to_be_present_in_element((By.ID, "stat-total"), str(before + 1)))


def test_06_mark_done_and_completed_filter(driver, wait):
    """Click Done -> the task is shown as completed, and the filter tabs list it correctly."""
    find_task(wait, TITLE).find_element(By.CLASS_NAME, "toggle-btn").click()
    task = find_task(wait, TITLE, extra_class="done")
    assert task.find_element(By.CLASS_NAME, "toggle-btn").text == "Undo"

    driver.find_element(By.ID, "filter-done").click()
    find_task(wait, TITLE)  # visible under "Completed"
    driver.find_element(By.ID, "filter-active").click()
    wait.until(EC.invisibility_of_element_located((By.XPATH, task_xpath(TITLE))))
    driver.find_element(By.ID, "filter-all").click()
    find_task(wait, TITLE)


def test_07_edit_task_title(driver, wait):
    """Edit the title inline and save it with Enter."""
    find_task(wait, TITLE).find_element(By.CLASS_NAME, "edit-btn").click()
    box = wait.until(EC.visibility_of_element_located((By.XPATH, task_xpath(TITLE) + "//input[contains(@class,'edit-input')]")))
    box.clear()
    box.send_keys(EDITED, Keys.ENTER)
    find_task(wait, EDITED)


def test_08_search_finds_task(driver, wait):
    """Typing in the search box shows only matching tasks."""
    search = driver.find_element(By.ID, "search-input")
    search.send_keys("(edited)")
    find_task(wait, EDITED)
    wait.until(lambda d: len(d.find_elements(By.CSS_SELECTOR, "#task-list li.task")) == 1)
    search.clear()
    search.send_keys(" ", Keys.BACKSPACE)  # fire the input event so the full list comes back


def test_09_delete_task(driver, wait):
    """Delete the task -> it disappears from the page and from the API."""
    open_home(driver, wait)
    find_task(wait, EDITED).find_element(By.CLASS_NAME, "delete-btn").click()
    wait.until(EC.invisibility_of_element_located((By.XPATH, task_xpath(EDITED))))
    titles = [t["title"] for t in read_json(driver, "/api/tasks")]
    assert EDITED not in titles
