"""D4 轮换验收用例：C 验收 B（任务清单与主页）、B 验收 A（应用基础与账号）。"""

import json
import re

from jinja2 import ChoiceLoader, DictLoader

from study import create_app
from study.db import get_db
from study.tasks import get_open_tasks


def _token(html):
    return re.search(r'name="csrf_token" value="([^"]+)"', html)[1]


def _submit(client, path, data=None):
    page = client.get(path if path in ("/register", "/login") else "/")
    token = _token(page.text)
    return client.post(path, data={"csrf_token": token, **(data or {})})


def test_c_accepts_b_two_tasks_one_done_focus_panel_only_offers_the_other(app, client):
    """C 的验收：建两个任务，完成一个，确认专注面板只能选择另一个。"""
    assert _submit(client, "/register", {
        "username": "同学一", "password": "sample-pass"
    }).location == "/"
    assert "还没有任务" in client.get("/").text

    assert _submit(client, "/tasks", {"title": "复习 B/S"}).location == "/"
    assert _submit(client, "/tasks", {"title": "整理笔记"}).location == "/"
    with app.app_context():
        rows = get_db().execute("SELECT id, title FROM tasks ORDER BY id").fetchall()
        bs_id, note_id = rows[0]["id"], rows[1]["id"]
        user_id = get_db().execute("SELECT id FROM users").fetchone()["id"]

    assert _submit(client, f"/tasks/{bs_id}/toggle").location == "/"
    assert "复习 B/S" in client.get("/").text
    assert "复习 B/S" not in client.get("/?filter=open").text
    assert "整理笔记" in client.get("/?filter=open").text

    # 刷新后记录仍在
    refreshed = app.test_client()
    with refreshed.session_transaction() as session:
        session["user_id"] = user_id
    assert "复习 B/S" in refreshed.get("/").text
    assert "整理笔记" in refreshed.get("/").text

    # 验证 focus/panel.html 实际收到的 open_tasks
    app.jinja_loader = ChoiceLoader([
        DictLoader({"focus/panel.html": '<div id="focus-tasks">{{ open_tasks | tojson }}</div>'}),
        app.jinja_loader,
    ])
    page = client.get("/").text
    match = re.search(r'<div id="focus-tasks">(.*?)</div>', page)
    assert match is not None
    assert json.loads(match[1]) == [{"id": note_id, "title": "整理笔记"}]
    with app.app_context():
        assert get_open_tasks(user_id) == [{"id": note_id, "title": "整理笔记"}]


def test_b_accepts_a_clean_start_and_account_switch(tmp_path):
    """B 的验收：从干净环境按说明初始化并启动，完成账号切换与数据隔离。"""
    fresh = create_app({
        "TESTING": True,
        "DATABASE": tmp_path / "clean.sqlite",
        "SECRET_KEY": "acceptance-only",
    })
    assert fresh.test_cli_runner().invoke(args=["init-db"]).exit_code == 0
    first = fresh.test_client()
    assert first.get("/").location == "/login"

    assert _submit(first, "/register", {
        "username": "同学一", "password": "sample-pass"
    }).location == "/"
    assert "同学一" in first.get("/").text
    assert _submit(first, "/tasks", {"title": "同学一的复习计划"}).location == "/"

    assert _submit(first, "/logout").location == "/login"
    assert first.get("/").location == "/login"
    assert _submit(first, "/login", {"username": "同学一", "password": "wrong-pass"}).status_code == 400
    assert first.get("/").location == "/login"

    # 另一个客户端（隐私窗口）注册第二个账号并切换登录
    second = fresh.test_client()
    assert second.get("/").location == "/login"
    assert _submit(second, "/register", {
        "username": "同学二", "password": "sample-pass"
    }).location == "/"
    assert "同学二" in second.get("/").text
    assert "同学一" not in second.get("/").text
    assert "同学一的复习计划" not in second.get("/").text

    assert _submit(second, "/logout").location == "/login"
    assert _submit(second, "/login", {
        "username": "同学一", "password": "sample-pass"
    }).location == "/"
    assert "同学一" in second.get("/").text
    assert "同学一的复习计划" in second.get("/").text

    # 重复执行 init-db 不破坏已有数据
    assert fresh.test_cli_runner().invoke(args=["init-db"]).exit_code == 0
    assert "同学一的复习计划" in second.get("/").text
