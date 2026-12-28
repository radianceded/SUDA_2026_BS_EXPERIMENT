"""C：专注计时、奶蛙反馈与今日统计的自动化测试。

使用团队 conftest 的 app/client 夹具；tasks 表在夹具中按 B 的约定临时创建，
因此本文件在 B 的分支尚未合入时也能独立通过。
"""

import re
from datetime import datetime, timedelta, timezone

import pytest

from study.db import get_db
from study.focus import BEIJING_TZ, daily_stats, day_bounds_utc, has_active_focus_for_task


@pytest.fixture
def tasks_table(app):
    with app.app_context():
        get_db().executescript(
            """
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                done INTEGER NOT NULL DEFAULT 0,
                deleted_at TEXT
            );
            """
        )
    return app


def csrf_token(client):
    page = client.get("/login")
    return re.search(r'name="csrf_token" value="([^"]+)"', page.text)[1]


def register(client, username="同学一", password="sample-pass"):
    token = csrf_token(client)
    response = client.post(
        "/register",
        data={"csrf_token": token, "username": username, "password": password},
    )
    assert response.location == "/"
    # 登录成功后会话重置，需从主页取新令牌用于后续 JSON 请求
    return re.search(r'name="csrf_token" value="([^"]+)"', client.get("/").text)[1]


def post_json(client, token, path, payload=None, include_csrf=True):
    headers = {"Content-Type": "application/json"}
    if include_csrf:
        headers["X-CSRFToken"] = token
    return client.post(path, json=payload or {}, headers=headers)


def add_task(app, user_id, title="复习 B/S", done=0, deleted_at=None):
    with app.app_context(), get_db() as db:
        cursor = db.execute(
            "INSERT INTO tasks (user_id, title, done, deleted_at) VALUES (?, ?, ?, ?)",
            (user_id, title, done, deleted_at),
        )
        return cursor.lastrowid


def current_user_id(app):
    with app.app_context():
        return get_db().execute("SELECT id FROM users ORDER BY id DESC LIMIT 1").fetchone()["id"]


def backdate_active(app, session_id, seconds):
    started = (datetime.now(timezone.utc) - timedelta(seconds=seconds)).isoformat(timespec="milliseconds")
    with app.app_context(), get_db() as db:
        db.execute("UPDATE focus_sessions SET started_at = ? WHERE id = ?", (started, session_id))


def test_status_requires_login(client):
    token = csrf_token(client)
    assert client.get("/focus/status").status_code == 401
    assert post_json(client, token, "/focus/start", {"task_id": 1}).status_code == 401


def test_missing_csrf_rejected(tasks_table, client):
    token = register(client)
    task_id = add_task(tasks_table, current_user_id(tasks_table))
    assert post_json(client, token, "/focus/start", {"task_id": task_id}, include_csrf=False).status_code == 400


def test_start_validates_ownership_and_state(tasks_table, client):
    token = register(client)
    user_id = current_user_id(tasks_table)
    task_id = add_task(tasks_table, user_id)
    done_id = add_task(tasks_table, user_id, "已完成", done=1)

    assert post_json(client, token, "/focus/start", {"task_id": "abc"}).status_code == 400
    assert client.post("/focus/start", data="not json", headers={
        "Content-Type": "text/plain", "X-CSRFToken": token,
    }).status_code == 400
    assert post_json(client, token, "/focus/start", {"task_id": 9999}).status_code == 404
    assert post_json(client, token, "/focus/start", {"task_id": done_id}).status_code == 409

    other = tasks_table.test_client()
    other_token = register(other, "同学二")
    assert post_json(other, other_token, "/focus/start", {"task_id": task_id}).status_code == 404

    first = post_json(client, token, "/focus/start", {"task_id": task_id})
    assert first.status_code == 201
    assert first.json["active"]["task_id"] == task_id
    assert first.json["today_seconds"] == 0
    assert first.json["today_count"] == 0

    second = post_json(client, token, "/focus/start", {"task_id": task_id})
    assert second.status_code == 409
    assert second.json["active"]["id"] == first.json["active"]["id"]
    with tasks_table.app_context():
        rows = get_db().execute("SELECT * FROM focus_sessions").fetchall()
        assert len(rows) == 1


def test_ten_seconds_flow_stats_and_frog_feedback(tasks_table, client):
    token = register(client)
    task_id = add_task(tasks_table, current_user_id(tasks_table))
    started = post_json(client, token, "/focus/start", {"task_id": task_id})
    session_id = started.json["active"]["id"]

    # 计时中不提前累计
    assert client.get("/focus/status").json["today_seconds"] == 0
    backdate_active(tasks_table, session_id, 10)

    stopped = post_json(client, token, f"/focus/{session_id}/stop")
    assert stopped.status_code == 200
    assert stopped.json["already_stopped"] is False
    assert stopped.json["active"] is None
    assert stopped.json["today_seconds"] == 10
    assert stopped.json["today_count"] == 1
    assert stopped.json["today_clock"] == "00:00:10"
    assert stopped.json["feedback"]["title"] == "奶蛙刚伸了个懒腰"
    assert stopped.json["duration_seconds"] == 10


def test_double_stop_not_counted_twice(tasks_table, client):
    token = register(client)
    task_id = add_task(tasks_table, current_user_id(tasks_table))
    session_id = post_json(client, token, "/focus/start", {"task_id": task_id}).json["active"]["id"]
    backdate_active(tasks_table, session_id, 10)

    first = post_json(client, token, f"/focus/{session_id}/stop")
    second = post_json(client, token, f"/focus/{session_id}/stop")
    assert first.status_code == 200 and second.status_code == 200
    assert second.json["already_stopped"] is True
    assert second.json["feedback"] is None
    assert second.json["today_seconds"] == 10
    assert second.json["today_count"] == 1
    with tasks_table.app_context():
        rows = get_db().execute("SELECT * FROM focus_sessions").fetchall()
        assert len(rows) == 1 and rows[0]["ended_at"] is not None


def test_refresh_recovery_and_feedback_on_page(tasks_table, client):
    token = register(client)
    task_id = add_task(tasks_table, current_user_id(tasks_table), "整理笔记")
    session_id = post_json(client, token, "/focus/start", {"task_id": task_id}).json["active"]["id"]

    home = client.get("/").text
    assert "focus-panel" in home
    assert f'data-session-id="{session_id}"' in home
    assert "整理笔记" in home
    assert client.get("/focus/status").json["active"]["id"] == session_id

    post_json(client, token, f"/focus/{session_id}/stop")
    refreshed = client.get("/").text
    assert "奶蛙刚伸了个懒腰" in refreshed
    assert "今日专注记录" in refreshed


def test_cross_account_stop_forbidden(tasks_table, client):
    token = register(client)
    task_id = add_task(tasks_table, current_user_id(tasks_table))
    session_id = post_json(client, token, "/focus/start", {"task_id": task_id}).json["active"]["id"]

    other = tasks_table.test_client()
    other_token = register(other, "同学二")
    assert post_json(other, other_token, f"/focus/{session_id}/stop").status_code == 404
    assert client.get("/focus/status").json["active"]["id"] == session_id
    assert post_json(client, token, f"/focus/{session_id}/stop").status_code == 200


def test_beijing_day_boundary_and_only_ended(tasks_table, client):
    token = register(client)
    user_id = current_user_id(tasks_table)
    start_iso, end_iso = day_bounds_utc()
    start_dt = datetime.fromisoformat(start_iso)
    in_day = lambda offset: (start_dt + timedelta(seconds=offset)).isoformat(timespec="milliseconds")

    with tasks_table.app_context(), get_db() as db:
        # 北京时间今日 00:00:00 前 11 秒 ~ 前 1 秒：归入昨天
        db.execute(
            "INSERT INTO focus_sessions (user_id, task_id, started_at, ended_at) VALUES (?, ?, ?, ?)",
            (user_id, 1, in_day(-11), in_day(-1)),
        )
        # 北京时间今日 00:00:01 ~ 00:00:11：归入今天
        db.execute(
            "INSERT INTO focus_sessions (user_id, task_id, started_at, ended_at) VALUES (?, ?, ?, ?)",
            (user_id, 1, in_day(1), in_day(11)),
        )
        # 今天开始、尚未结束：不应计入
        db.execute(
            "INSERT INTO focus_sessions (user_id, task_id, started_at) VALUES (?, ?, ?)",
            (user_id, 1, in_day(30)),
        )
    with tasks_table.app_context():
        stats = daily_stats(user_id)
        assert stats["today_seconds"] == 10
        assert stats["today_count"] == 1
        # 结束日期按 UTC+8 计算
        assert stats["today_date"] == datetime.now(timezone.utc).astimezone(BEIJING_TZ).date().isoformat()


def test_focus_blocks_task_operations_until_stopped(tasks_table, client):
    token = register(client)
    user_id = current_user_id(tasks_table)
    task_id = add_task(tasks_table, user_id)
    session_id = post_json(client, token, "/focus/start", {"task_id": task_id}).json["active"]["id"]

    with tasks_table.app_context():
        assert has_active_focus_for_task(user_id, task_id) is True
        assert has_active_focus_for_task(user_id, task_id + 100) is False
    post_json(client, token, f"/focus/{session_id}/stop")
    with tasks_table.app_context():
        assert has_active_focus_for_task(user_id, task_id) is False


def test_soft_deleted_task_keeps_history(tasks_table, client):
    token = register(client)
    user_id = current_user_id(tasks_table)
    task_id = add_task(tasks_table, user_id, "历史任务")
    session_id = post_json(client, token, "/focus/start", {"task_id": task_id}).json["active"]["id"]
    post_json(client, token, f"/focus/{session_id}/stop")

    with tasks_table.app_context(), get_db() as db:
        db.execute(
            "UPDATE tasks SET deleted_at = ? WHERE id = ?",
            (datetime.now(timezone.utc).isoformat(timespec="milliseconds"), task_id),
        )
    status = client.get("/focus/status").json
    assert status["today_count"] == 1
    # 软删除保留任务行，历史记录仍能显示原任务标题
    assert status["today_sessions"][0]["task_title"] == "历史任务"
