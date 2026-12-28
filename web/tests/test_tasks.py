import re

from study.db import get_db
from study.tasks import get_open_tasks


def _token(html):
    return re.search(r'name="csrf_token" value="([^"]+)"', html)[1]


def register(client, username="同学一", password="sample-pass"):
    page = client.get("/register")
    return client.post("/register", data={
        "csrf_token": _token(page.text), "username": username, "password": password,
    })


def post(client, path, data=None):
    page = client.get("/")
    assert page.status_code == 200
    return client.post(path, data={"csrf_token": _token(page.text), **(data or {})})


def _make_focus_table(app):
    with app.app_context(), get_db() as db:
        db.executescript(
            """CREATE TABLE IF NOT EXISTS focus_sessions (
                   id INTEGER PRIMARY KEY AUTOINCREMENT,
                   user_id INTEGER NOT NULL,
                   task_id INTEGER NOT NULL,
                   started_at TEXT NOT NULL,
                   ended_at TEXT
               );"""
        )


def test_empty_list_and_persistence(client, app):
    assert register(client).location == "/"
    assert "还没有任务" in client.get("/").text

    assert post(client, "/tasks", {"title": "  复习 B/S  "}).location == "/"
    page = client.get("/").text
    assert "复习 B/S" in page
    assert "  复习 B/S  " not in page

    another = app.test_client()
    assert another.get("/").location == "/login"
    assert register(another, "同学二").location == "/"
    assert "复习 B/S" not in another.get("/").text
    assert post(client, "/tasks", {"title": "整理笔记"}).location == "/"
    assert "整理笔记" in client.get("/").text


def test_empty_title_rejected(client, app):
    register(client)
    assert post(client, "/tasks", {"title": "   "}).status_code == 400
    assert post(client, "/tasks", {"title": "a" * 201}).status_code == 400
    with app.app_context():
        assert get_db().execute("SELECT COUNT(*) FROM tasks").fetchone()[0] == 0

    assert post(client, "/tasks", {"title": "复习 B/S"}).location == "/"
    with app.app_context():
        task_id = get_db().execute("SELECT id FROM tasks").fetchone()["id"]
    assert post(client, f"/tasks/{task_id}/rename", {"title": ""}).status_code == 400
    with app.app_context():
        assert get_db().execute("SELECT title FROM tasks").fetchone()["title"] == "复习 B/S"


def test_crud_filter_and_restore(client, app):
    register(client)
    assert post(client, "/tasks", {"title": "复习 B/S"}).location == "/"
    assert post(client, "/tasks", {"title": "背单词"}).location == "/"
    with app.app_context():
        rows = get_db().execute("SELECT id, title FROM tasks ORDER BY id").fetchall()
    ids = {row["title"]: row["id"] for row in rows}
    bs_id, word_id = ids["复习 B/S"], ids["背单词"]

    assert post(client, f"/tasks/{bs_id}/rename", {"title": "复习 B/S 架构"}).location == "/"
    assert "复习 B/S 架构" in client.get("/").text

    assert post(client, f"/tasks/{bs_id}/toggle").location == "/"
    assert "只看未完成" in client.get("/").text
    open_only = client.get("/?filter=open").text
    assert "复习 B/S 架构" not in open_only
    assert "背单词" in open_only

    assert post(client, f"/tasks/{bs_id}/toggle").location == "/"
    assert "复习 B/S 架构" in client.get("/?filter=open").text

    assert post(client, f"/tasks/{word_id}/delete").location == "/"
    assert "背单词" not in client.get("/").text
    with app.app_context():
        assert get_db().execute("SELECT COUNT(*) FROM tasks").fetchone()[0] == 1


def test_cross_account_modification(client, app):
    register(client)
    post(client, "/tasks", {"title": "同学一的秘密任务"})
    with app.app_context():
        task_id = get_db().execute("SELECT id FROM tasks").fetchone()["id"]
        user_one = get_db().execute("SELECT id FROM users WHERE username = '同学一'").fetchone()["id"]

    other = app.test_client()
    register(other, "同学二")
    for path, data in [
        (f"/tasks/{task_id}/rename", {"title": "改掉"}),
        (f"/tasks/{task_id}/toggle", {}),
        (f"/tasks/{task_id}/delete", {}),
    ]:
        assert post(other, path, data).status_code == 404

    assert "同学一的秘密任务" not in other.get("/").text
    with app.app_context():
        row = get_db().execute("SELECT title, done, deleted_at FROM tasks WHERE id = ?", (task_id,)).fetchone()
        assert (row["title"], row["done"], row["deleted_at"]) == ("同学一的秘密任务", 0, None)
        user_two = get_db().execute("SELECT id FROM users WHERE username = '同学二'").fetchone()["id"]
    with app.app_context():
        assert get_open_tasks(user_one) == [{"id": task_id, "title": "同学一的秘密任务"}]
        assert get_open_tasks(user_two) == []


def test_open_tasks_helper(client, app):
    register(client)
    post(client, "/tasks", {"title": "A"})
    post(client, "/tasks", {"title": "B"})
    with app.app_context():
        rows = get_db().execute("SELECT id, title FROM tasks ORDER BY id").fetchall()
        user_id = get_db().execute("SELECT id FROM users").fetchone()["id"]
        a_id, b_id = rows[0]["id"], rows[1]["id"]
    with app.app_context():
        assert get_open_tasks(user_id) == [
            {"id": b_id, "title": "B"}, {"id": a_id, "title": "A"}
        ]

    post(client, f"/tasks/{a_id}/toggle")
    with app.app_context():
        assert get_open_tasks(user_id) == [{"id": b_id, "title": "B"}]

    post(client, f"/tasks/{b_id}/delete")
    with app.app_context():
        assert get_open_tasks(user_id) == []


def test_soft_delete_when_focus_history_exists(client, app):
    register(client)
    post(client, "/tasks", {"title": "有记录的任务"})
    with app.app_context():
        task_id = get_db().execute("SELECT id FROM tasks").fetchone()["id"]
        user_id = get_db().execute("SELECT id FROM users").fetchone()["id"]

    headers = {"X-CSRFToken": _token(client.get("/").text)}
    started = client.post("/focus/start", json={"task_id": task_id}, headers=headers)
    assert started.status_code == 201
    session_id = started.json["active"]["id"]
    assert client.post(f"/focus/{session_id}/stop", headers=headers).status_code == 200

    assert post(client, f"/tasks/{task_id}/delete").location == "/"
    page = client.get("/").text
    assert f'data-task-id="{task_id}"' not in page
    assert f'<option value="{task_id}">' not in page
    assert '<span class="fp-h-task">有记录的任务</span>' in page
    with app.app_context():
        row = get_db().execute("SELECT deleted_at FROM tasks WHERE id = ?", (task_id,)).fetchone()
        assert row is not None and row["deleted_at"] is not None
    with app.app_context():
        assert get_open_tasks(user_id) == []


def test_active_focus_blocks_toggle_and_delete(client, app):
    register(client)
    post(client, "/tasks", {"title": "专注中"})
    _make_focus_table(app)
    with app.app_context():
        task_id = get_db().execute("SELECT id FROM tasks").fetchone()["id"]
        user_id = get_db().execute("SELECT id FROM users").fetchone()["id"]
        with get_db() as db:
            db.execute(
                """INSERT INTO focus_sessions (user_id, task_id, started_at, ended_at)
                   VALUES (?, ?, '2026-12-28T00:00:00+00:00', NULL)""",
                (user_id, task_id),
            )

    assert post(client, f"/tasks/{task_id}/toggle").status_code == 409
    assert post(client, f"/tasks/{task_id}/delete").status_code == 409
    assert post(client, f"/tasks/{task_id}/rename", {"title": "专注中·改名"}).location == "/"
    with app.app_context():
        row = get_db().execute("SELECT title, done, deleted_at FROM tasks WHERE id = ?", (task_id,)).fetchone()
        assert (row["title"], row["done"], row["deleted_at"]) == ("专注中·改名", 0, None)


def test_missing_csrf(client):
    register(client)
    post(client, "/tasks", {"title": "任务"})
    with client.application.app_context():
        task_id = get_db().execute("SELECT id FROM tasks").fetchone()["id"]
    for path in [
        "/tasks",
        f"/tasks/{task_id}/rename",
        f"/tasks/{task_id}/toggle",
        f"/tasks/{task_id}/delete",
    ]:
        assert client.post(path).status_code == 400


def test_init_db_is_idempotent(app):
    for _ in range(2):
        result = app.test_cli_runner().invoke(args=["init-db"])
        assert result.exit_code == 0, result.output
    with app.app_context():
        assert get_db().execute("SELECT COUNT(*) FROM tasks").fetchone()[0] == 0
