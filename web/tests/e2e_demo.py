"""C：真实浏览器端到端验收与截图脚本。

在 web/ 目录运行：python tests/e2e_demo.py
脚本自建临时数据库并在独立线程启动 Flask，不依赖已运行的服务。
B 的任务界面合入前，脚本直接在临时数据库插入两条未完成任务，
让专注面板的下拉框具备真实可选项，完整演练计划中的计时验收流程。
"""

import sqlite3
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

from study import create_app
from study.db import get_db
SHOTS = ROOT / "docs" / "screenshots"
BASE = "http://127.0.0.1:5051"


def log(message):
    print(message, flush=True)


def seed_task(db_path, user_id, title):
    with sqlite3.connect(db_path) as db:
        db.execute(
            "INSERT INTO tasks (user_id, title, done, deleted_at) VALUES (?, ?, 0, NULL)",
            (user_id, title),
        )


def register_via_ui(page, username):
    page.goto(BASE + "/register")
    page.fill('input[name="username"]', username)
    page.fill('input[name="password"]', "sample-pass")
    page.click('button[type="submit"], main button')
    page.wait_for_url(BASE + "/")


def main():
    SHOTS.mkdir(parents=True, exist_ok=True)
    db_path = ROOT / "instance" / "e2e_demo.sqlite"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()

    app = create_app({"DATABASE": db_path, "SECRET_KEY": "e2e-only"})
    with app.app_context():
        runner = app.test_cli_runner().invoke(args=["init-db"])
        assert runner.exit_code == 0, runner.output
        # B 的任务表尚未合入时建立同等结构，仅用于端到端演示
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

    server = make_server("127.0.0.1", 5051, app, threaded=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    errors = []
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(viewport={"width": 1280, "height": 960})
            page = context.new_page()
            page.on("pageerror", lambda err: errors.append(str(err)))

            register_via_ui(page, "同学一")
            with app.app_context():
                user_id = get_db().execute("SELECT id FROM users WHERE username = '同学一'").fetchone()["id"]
            seed_task(db_path, user_id, "复习 B/S")
            seed_task(db_path, user_id, "整理笔记")
            page.reload(wait_until="networkidle")

            assert page.locator("#today-clock").inner_text() == "00:00:00"
            assert page.locator("#today-count").inner_text() == "0 次"
            page.screenshot(path=str(SHOTS / "01-计时前.png"), full_page=True)
            log("步骤1：注册登录同学一并建好两个任务，今日统计为 00:00:00 / 0 次")

            page.select_option("#focus-task-select", label="复习 B/S")
            page.click("#focus-start-btn")
            page.wait_for_selector("#focus-stop-btn:not(.hidden)")
            log("步骤2：开始专注，服务端生成进行中记录")

            page.wait_for_timeout(5000)
            page.reload(wait_until="networkidle")
            page.wait_for_selector("#focus-stop-btn:not(.hidden)")
            assert "正在专注：复习 B/S" in page.locator("#focus-active-task").inner_text()
            log("步骤3：计时中途刷新页面，服务端状态恢复")

            page.wait_for_timeout(5500)
            assert page.locator("#today-clock").inner_text() == "00:00:00"
            page.screenshot(path=str(SHOTS / "02-计时中.png"), full_page=True)
            log("步骤4：计时约 10 秒，进行中不提前累计，已截图")

            session_id = page.locator("#focus-stop-btn").get_attribute("data-session-id")
            page.click("#focus-stop-btn")
            page.wait_for_selector("#focus-feedback:not(.hidden)")
            assert page.locator("#today-count").inner_text() == "1 次"
            assert page.locator("#feedback-title").inner_text() == "奶蛙刚伸了个懒腰"
            assert page.locator("#focus-history li").count() == 1
            log("步骤5：结束专注，今日累计约 10 秒、1 次，奶蛙反馈出现")

            # 连续第二次结束，验证幂等
            token = page.locator("#focus-csrf-token").input_value()
            second = page.evaluate(
                """async ([id, token]) => {
                    const r = await fetch('/focus/' + id + '/stop', {
                        method: 'POST',
                        headers: {'Content-Type': 'application/json', 'X-CSRFToken': token},
                        body: '{}'
                    });
                    return {status: r.status, body: await r.json()};
                }""",
                [session_id, token],
            )
            assert second["status"] == 200 and second["body"]["already_stopped"] is True
            assert second["body"]["today_count"] == 1
            log("步骤6：重复结束一次，返回 already_stopped，今日统计不翻倍")

            page.reload(wait_until="networkidle")
            assert page.locator("#today-count").inner_text() == "1 次"
            assert "奶蛙刚伸了个懒腰" in page.locator("#feedback-title").inner_text()
            page.screenshot(path=str(SHOTS / "03-计时后.png"), full_page=True)
            log("步骤7：刷新后反馈与统计仍在，已截图")

            # 切换账号验证隔离
            page.click('form[action="/logout"] button')
            page.wait_for_url(BASE + "/login")
            register_via_ui(page, "同学二")
            assert page.locator("#today-clock").inner_text() == "00:00:00"
            assert page.locator("#today-count").inner_text() == "0 次"
            log("步骤8：切换账号后今日统计归零，看不到同学一的记录")

            assert not errors, "前端 JS 异常: " + str(errors)
            log("验收通过：无前端 JS 异常")
            browser.close()
    finally:
        server.shutdown()
        thread.join(timeout=5)


if __name__ == "__main__":
    main()
