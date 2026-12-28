from datetime import datetime, timezone

from flask import Blueprint, abort, g, redirect, render_template, request, url_for

from .auth import login_required
from .db import get_db

bp = Blueprint("tasks", __name__)

MAX_TITLE_LENGTH = 200
TITLE_ERROR = "任务标题不能为空，且不能超过 200 个字符。"


def _table_exists(db, name):
    return db.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)
    ).fetchone() is not None


def _has_active_focus(db, task_id, user_id):
    """Check whether this user has a running focus session on the task."""
    if not _table_exists(db, "focus_sessions"):
        return False
    return db.execute(
        """SELECT 1 FROM focus_sessions
           WHERE task_id = ? AND user_id = ? AND ended_at IS NULL LIMIT 1""",
        (task_id, user_id),
    ).fetchone() is not None


def _has_focus_history(db, task_id):
    """Check whether the task has any focus record, which requires a soft delete."""
    if not _table_exists(db, "focus_sessions"):
        return False
    return db.execute(
        "SELECT 1 FROM focus_sessions WHERE task_id = ? LIMIT 1", (task_id,)
    ).fetchone() is not None


def get_open_tasks(user_id):
    """Return the user's unfinished, non-deleted tasks as {id, title} dicts."""
    rows = get_db().execute(
        """SELECT id, title FROM tasks
           WHERE user_id = ? AND done = 0 AND deleted_at IS NULL
           ORDER BY id DESC""",
        (user_id,),
    ).fetchall()
    return [{"id": row["id"], "title": row["title"]} for row in rows]


def _owned_task(db, task_id):
    return db.execute(
        "SELECT * FROM tasks WHERE id = ? AND user_id = ? AND deleted_at IS NULL",
        (task_id, g.user["id"]),
    ).fetchone()


def _submitted_title():
    title = request.form.get("title", "").strip()
    return title if 1 <= len(title) <= MAX_TITLE_LENGTH else None


def _render_index(error=None, status=200):
    db = get_db()
    only_open = request.args.get("filter") == "open"
    sql = "SELECT id, title, done FROM tasks WHERE user_id = ? AND deleted_at IS NULL"
    if only_open:
        sql += " AND done = 0"
    sql += " ORDER BY done ASC, id DESC"
    tasks = db.execute(sql, (g.user["id"],)).fetchall()
    return render_template(
        "index.html",
        tasks=tasks,
        only_open=only_open,
        open_tasks=get_open_tasks(g.user["id"]),
        error=error,
    ), status


@bp.get("/")
@login_required
def index():
    return _render_index()


@bp.post("/tasks")
@login_required
def create():
    title = _submitted_title()
    if title is None:
        return _render_index(TITLE_ERROR, 400)
    with get_db() as db:
        db.execute(
            "INSERT INTO tasks (user_id, title) VALUES (?, ?)", (g.user["id"], title)
        )
    return redirect(url_for("tasks.index"))


@bp.post("/tasks/<int:task_id>/rename")
@login_required
def rename(task_id):
    db = get_db()
    if _owned_task(db, task_id) is None:
        abort(404)
    title = _submitted_title()
    if title is None:
        return _render_index(TITLE_ERROR, 400)
    with db:
        db.execute(
            "UPDATE tasks SET title = ? WHERE id = ? AND user_id = ?",
            (title, task_id, g.user["id"]),
        )
    return redirect(url_for("tasks.index"))


@bp.post("/tasks/<int:task_id>/toggle")
@login_required
def toggle(task_id):
    db = get_db()
    task = _owned_task(db, task_id)
    if task is None:
        abort(404)
    if _has_active_focus(db, task_id, g.user["id"]):
        abort(409)
    with db:
        db.execute(
            "UPDATE tasks SET done = ? WHERE id = ? AND user_id = ?",
            (0 if task["done"] else 1, task_id, g.user["id"]),
        )
    return redirect(url_for("tasks.index"))


@bp.post("/tasks/<int:task_id>/delete")
@login_required
def delete(task_id):
    db = get_db()
    if _owned_task(db, task_id) is None:
        abort(404)
    if _has_active_focus(db, task_id, g.user["id"]):
        abort(409)
    if _has_focus_history(db, task_id):
        with db:
            db.execute(
                "UPDATE tasks SET deleted_at = ? WHERE id = ? AND user_id = ?",
                (datetime.now(timezone.utc).isoformat(), task_id, g.user["id"]),
            )
    else:
        with db:
            db.execute(
                "DELETE FROM tasks WHERE id = ? AND user_id = ?",
                (task_id, g.user["id"]),
            )
    return redirect(url_for("tasks.index"))
