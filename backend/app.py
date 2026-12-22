"""Student Task Tracker - backend REST API (Flask + PostgreSQL).

The frontend (nginx + JavaScript) calls these JSON endpoints under /api.
"""
import os
import socket
import time
from contextlib import contextmanager
from datetime import date

import psycopg2
import psycopg2.extras
from flask import Flask, jsonify, request

app = Flask(__name__)

APP_VERSION = os.environ.get("APP_VERSION", "2.0")
# Shown in the UI footer so you can see which container / pod answered.
SERVER_NAME = os.environ.get("SERVER_NAME") or socket.gethostname()

PRIORITIES = ("Low", "Medium", "High")
CATEGORIES = ("Study", "Assignment", "Exam", "Project", "Personal")
COLUMNS = "id, title, priority, category, due_date, done, created_at"

SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
    id         SERIAL PRIMARY KEY,
    title      VARCHAR(200) NOT NULL,
    priority   VARCHAR(10)  NOT NULL DEFAULT 'Medium',
    category   VARCHAR(20)  NOT NULL DEFAULT 'Study',
    due_date   DATE,
    done       BOOLEAN      NOT NULL DEFAULT FALSE,
    created_at TIMESTAMP    NOT NULL DEFAULT NOW()
)
"""


# ---------------------------------------------------------------- database
def get_conn():
    return psycopg2.connect(
        host=os.environ.get("DB_HOST", "db"),
        port=os.environ.get("DB_PORT", "5432"),
        dbname=os.environ["POSTGRES_DB"],
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        connect_timeout=3,
    )


@contextmanager
def db_cursor():
    """Open a connection, commit on success / rollback on error, always close it.
    Rows come back as dicts, so they can be returned as JSON directly."""
    conn = get_conn()
    try:
        with conn, conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            yield cur
    finally:
        conn.close()


def init_db(retries=20, delay=2):
    """Wait for the database (its container may still be starting), then make sure
    the table exists. db/init.sql creates it too; this keeps the API working with
    any empty Postgres, e.g. the one GitHub Actions starts for the tests."""
    for attempt in range(1, retries + 1):
        try:
            with db_cursor() as cur:
                cur.execute(SCHEMA)
            print(f"Database ready (attempt {attempt})", flush=True)
            return
        except psycopg2.OperationalError as e:
            print(f"Waiting for database ({attempt}/{retries}): {e}", flush=True)
            time.sleep(delay)
    raise RuntimeError("Could not connect to the database")


def serialize(row):
    row = dict(row)
    row["due_date"] = row["due_date"].isoformat() if row["due_date"] else None
    row["created_at"] = row["created_at"].isoformat(timespec="seconds")
    row["overdue"] = bool(row["due_date"] and not row["done"] and row["due_date"] < date.today().isoformat())
    return row


def error(message, status=400):
    return jsonify({"error": message}), status


def validate(data, partial=False):
    """Check the JSON body. Returns (clean_fields, error_message)."""
    clean = {}
    if "title" in data or not partial:
        title = str(data.get("title", "")).strip()
        if not title:
            return None, "title is required"
        if len(title) > 200:
            return None, "title must be at most 200 characters"
        clean["title"] = title
    if "priority" in data or not partial:
        priority = data.get("priority", "Medium")
        if priority not in PRIORITIES:
            return None, f"priority must be one of {', '.join(PRIORITIES)}"
        clean["priority"] = priority
    if "category" in data or not partial:
        category = data.get("category", "Study")
        if category not in CATEGORIES:
            return None, f"category must be one of {', '.join(CATEGORIES)}"
        clean["category"] = category
    if "due_date" in data or not partial:
        due = data.get("due_date") or None
        if due:
            try:
                date.fromisoformat(due)
            except (TypeError, ValueError):
                return None, "due_date must be YYYY-MM-DD"
        clean["due_date"] = due
    if "done" in data:
        if not isinstance(data["done"], bool):
            return None, "done must be true or false"
        clean["done"] = data["done"]
    return clean, None


# ---------------------------------------------------------------- routes
@app.get("/api/health")
def health():
    """Used by Docker/Kubernetes health checks: is the API up and can it reach the DB?"""
    try:
        with db_cursor() as cur:
            cur.execute("SELECT 1")
        return {"status": "ok", "database": "connected", "server": SERVER_NAME}, 200
    except psycopg2.Error:
        return {"status": "error", "database": "unreachable", "server": SERVER_NAME}, 503


@app.get("/api/info")
def info():
    return {"app": "Student Task Tracker API", "version": APP_VERSION, "server": SERVER_NAME,
            "priorities": PRIORITIES, "categories": CATEGORIES}


@app.get("/api/tasks")
def list_tasks():
    """Optional filters: ?status=all|active|done  ?category=Exam  ?q=search-text"""
    where, params = [], []
    status = request.args.get("status", "all")
    if status == "active":
        where.append("done = FALSE")
    elif status == "done":
        where.append("done = TRUE")
    category = request.args.get("category")
    if category:
        where.append("category = %s")
        params.append(category)
    q = request.args.get("q", "").strip()
    if q:
        where.append("title ILIKE %s")
        params.append(f"%{q}%")
    sql = f"SELECT {COLUMNS} FROM tasks"
    if where:
        sql += " WHERE " + " AND ".join(where)
    # unfinished first, then nearest due date, then newest
    sql += " ORDER BY done, due_date NULLS LAST, id DESC"
    with db_cursor() as cur:
        cur.execute(sql, params)
        return jsonify([serialize(r) for r in cur.fetchall()])


@app.get("/api/tasks/<int:task_id>")
def get_task(task_id):
    with db_cursor() as cur:
        cur.execute(f"SELECT {COLUMNS} FROM tasks WHERE id = %s", (task_id,))
        row = cur.fetchone()
    return jsonify(serialize(row)) if row else error("task not found", 404)


@app.post("/api/tasks")
def create_task():
    clean, msg = validate(request.get_json(silent=True) or {})
    if msg:
        return error(msg)
    with db_cursor() as cur:
        cur.execute(
            f"INSERT INTO tasks (title, priority, category, due_date) VALUES (%s, %s, %s, %s) RETURNING {COLUMNS}",
            (clean["title"], clean["priority"], clean["category"], clean["due_date"]),
        )
        return jsonify(serialize(cur.fetchone())), 201


@app.put("/api/tasks/<int:task_id>")
def update_task(task_id):
    """Partial update: send only the fields to change, e.g. {"done": true}."""
    clean, msg = validate(request.get_json(silent=True) or {}, partial=True)
    if msg:
        return error(msg)
    if not clean:
        return error("nothing to update")
    sets = ", ".join(f"{field} = %s" for field in clean)  # field names come from validate(), not the user
    with db_cursor() as cur:
        cur.execute(f"UPDATE tasks SET {sets} WHERE id = %s RETURNING {COLUMNS}", (*clean.values(), task_id))
        row = cur.fetchone()
    return jsonify(serialize(row)) if row else error("task not found", 404)


@app.delete("/api/tasks/<int:task_id>")
def delete_task(task_id):
    with db_cursor() as cur:
        cur.execute("DELETE FROM tasks WHERE id = %s RETURNING id", (task_id,))
        row = cur.fetchone()
    return ("", 204) if row else error("task not found", 404)


@app.get("/api/stats")
def stats():
    with db_cursor() as cur:
        cur.execute(
            """SELECT COUNT(*) AS total,
                      COUNT(*) FILTER (WHERE done) AS done,
                      COUNT(*) FILTER (WHERE NOT done) AS active,
                      COUNT(*) FILTER (WHERE NOT done AND due_date < CURRENT_DATE) AS overdue
               FROM tasks"""
        )
        result = dict(cur.fetchone())
        cur.execute("SELECT category, COUNT(*) AS n FROM tasks GROUP BY category ORDER BY category")
        result["by_category"] = {r["category"]: r["n"] for r in cur.fetchall()}
    return jsonify(result)


@app.errorhandler(404)
def not_found(_):
    return error("endpoint not found", 404)


init_db()
