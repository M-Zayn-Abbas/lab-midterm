"""Automated API tests for the backend (run by the CI pipeline).

They need a running PostgreSQL. The DB settings come from environment variables:
    POSTGRES_DB, POSTGRES_USER, POSTGRES_PASSWORD, DB_HOST, DB_PORT
Run:  cd backend && pytest -v
Every test cleans up the tasks it creates, so other data in the database is left alone.
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from app import app  # noqa: E402  (importing app also waits for the DB and creates the table)


@pytest.fixture
def client():
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c


@pytest.fixture
def task(client):
    """A task created for one test and deleted afterwards."""
    res = client.post("/api/tasks", json={"title": "pytest task", "priority": "High",
                                          "category": "Exam", "due_date": "2030-01-15"})
    yield res.get_json()
    client.delete(f"/api/tasks/{res.get_json()['id']}")


def test_health_reports_database_connected(client):
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.get_json()["database"] == "connected"


def test_create_task_returns_201_and_the_task(task):
    assert task["id"] > 0
    assert task["title"] == "pytest task"
    assert task["priority"] == "High"
    assert task["category"] == "Exam"
    assert task["due_date"] == "2030-01-15"
    assert task["done"] is False


def test_created_task_appears_in_list(client, task):
    ids = [t["id"] for t in client.get("/api/tasks").get_json()]
    assert task["id"] in ids


def test_title_is_required(client):
    res = client.post("/api/tasks", json={"title": "   "})
    assert res.status_code == 400
    assert "title" in res.get_json()["error"]


def test_invalid_priority_is_rejected(client):
    res = client.post("/api/tasks", json={"title": "x", "priority": "Urgent"})
    assert res.status_code == 400


def test_invalid_date_is_rejected(client):
    res = client.post("/api/tasks", json={"title": "x", "due_date": "15-01-2030"})
    assert res.status_code == 400


def test_mark_task_done_and_filter_by_status(client, task):
    res = client.put(f"/api/tasks/{task['id']}", json={"done": True})
    assert res.status_code == 200 and res.get_json()["done"] is True
    done_ids = [t["id"] for t in client.get("/api/tasks?status=done").get_json()]
    active_ids = [t["id"] for t in client.get("/api/tasks?status=active").get_json()]
    assert task["id"] in done_ids and task["id"] not in active_ids


def test_edit_title(client, task):
    res = client.put(f"/api/tasks/{task['id']}", json={"title": "renamed by pytest"})
    assert res.get_json()["title"] == "renamed by pytest"


def test_search_and_category_filter(client, task):
    found = client.get("/api/tasks?q=pytest&category=Exam").get_json()
    assert task["id"] in [t["id"] for t in found]
    other = client.get("/api/tasks?category=Personal").get_json()
    assert task["id"] not in [t["id"] for t in other]


def test_stats_counts_tasks(client):
    before = client.get("/api/stats").get_json()
    res = client.post("/api/tasks", json={"title": "stats task", "due_date": "2000-01-01"})
    after = client.get("/api/stats").get_json()
    client.delete(f"/api/tasks/{res.get_json()['id']}")
    assert after["total"] == before["total"] + 1
    assert after["overdue"] == before["overdue"] + 1  # due date in the past and not done


def test_delete_task_then_404(client):
    task_id = client.post("/api/tasks", json={"title": "to delete"}).get_json()["id"]
    assert client.delete(f"/api/tasks/{task_id}").status_code == 204
    assert client.get(f"/api/tasks/{task_id}").status_code == 404
