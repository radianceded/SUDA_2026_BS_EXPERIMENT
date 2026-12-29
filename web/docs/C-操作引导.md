# C 部分操作引导（专注计时、奶蛙与统计）

本引导在团队仓库的 `web/` 目录执行，覆盖 C 部分的启动、演示、验收与合并对接。

## 1. C 的文件清单

| 归属 | 文件路径 | 说明 |
|---|---|---|
| C | `study/focus.sql` | `focus_sessions` 表与「每人一条进行中记录」部分唯一索引 |
| C | `study/focus.py` | focus 蓝图、3 个路由、状态注入、计时统计与奶蛙反馈、`has_active_focus_for_task` |
| C | `study/templates/focus/panel.html` | 独立专注面板模板 |
| C | `study/static/focus.css`、`focus.js` | 面板局部样式与脚本 |
| C | `tests/test_focus.py` | C 的 10 项 pytest 自动化测试 |
| C | `tests/e2e_demo.py` | 浏览器端到端演示验收与截图脚本 |
| C | `docs/C-专注计时奶蛙与统计.md`、`docs/C-操作引导.md`、`docs/screenshots/` | C 的报告章节、操作引导、计时前/中/后截图 |

为接入团队应用，另有以下三处最小改动（按 `web/README.md` 第 37–43 行约定）：`study/__init__.py` 注册蓝图、`study/db.py` 加载 `focus.sql`、`study/templates/index.html` 增加 `{% include 'focus/panel.html' %}`。

## 2. 环境准备与启动

1. 在 `web/` 目录建立虚拟环境并安装依赖：

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install -r requirements-dev.txt
   python -m pip install playwright
   python -m playwright install chromium
   ```

2. 初始化数据库并启动服务：

   ```powershell
   python -m flask --app study init-db
   python -m flask --app study run
   ```

3. 浏览器打开 `http://127.0.0.1:5000/register`。密码需 8–128 个字符，注册成功自动登录。数据库与密钥位于 `web/instance/`，已由 `.gitignore` 忽略。

> 要重来一遍时停止服务，删除 `web/instance/study.sqlite`，再执行 `init-db` 与启动命令。

## 3. 一次完整演示怎么走

B 的任务清单已合入 `main`：主页由 `tasks.index` 提供，并通过 `{% include 'focus/panel.html' %}` 与 `open_tasks` 将当前用户未完成任务传入专注面板。

| 步骤 | 页面操作 | 预期现象 |
|---|---|---|
| 1 | 注册并登录一个账号 | 跳转主页，右侧专注面板今日时长 `00:00:00`、`0 次` |
| 2 | 在任务列表新建「复习 B/S」「整理笔记」 | 下拉框同步出现两条未完成任务 |
| 3 | 选中「复习 B/S」→ 点击「开始专注」 | 计时器走秒、奶蛙进入专注表情；该任务显示「专注中」且勾选/改名/删除禁用；**今日累计时长仍为 `00:00:00`** |
| 4 | 等待约 10 秒后按 F5 刷新 | 计时不中断，仍显示「正在专注：复习 B/S」，流逝时间按服务端 `started_at` 恢复 |
| 5 | 点击「结束专注」（连续点两次也可） | 今日累计时长增加约 10 秒、完成次数 `1 次`；出现奶蛙反馈卡片；今日专注记录 1 条；第二次结束提示「未重复计入」 |
| 6 | 勾选「复习 B/S」完成，刷新页面 | 任务已完成；专注统计与历史记录仍在 |
| 7 | 退出登录，注册或登录另一账号 | 看不到上一人的任务，今日时长 `00:00:00`、`0 次` |

对应截图见 `docs/screenshots/01-计时前.png`、`02-计时中.png`、`03-计时后.png`。

## 4. A 的验收操作（计时 10 秒 + 刷新 + 结束两次）

1. 登录并新建任务「复习 B/S」，点击「开始专注」。
2. 计时约 10 秒期间刷新一次浏览器，确认计时从服务端恢复。
3. 结束时快速双击「结束专注」，或在浏览器控制台对同一 `session_id` 连续发送两次带 `X-CSRFToken` 头的 `POST /focus/<id>/stop`。
4. 核对 `GET /focus/status` 与页面：`active` 为 `null`、`today_count` 为 `1`、`today_seconds` 约 `10`，数据库 `focus_sessions` 本人当日记录只有 1 条且 `ended_at` 非空。

## 5. 自动化验收命令

```powershell
# 在 web/ 目录执行，三方合入后 31 项全部通过（A 5 + B 9 + C 10 + D4 验收 2）
python -m pytest -q

# 真实浏览器端到端验收（自建临时数据库与 5051 端口服务，需 playwright + chromium）
python tests/e2e_demo.py
```

C 验收 B （计划 5.1）：建 `Task-A`、`Task-B` 两个任务，勾选完成 `Task-A` 并刷新，专注面板 `#focus-task-select` 仅剩 `Task-B`。D5 全新目录复跑：克隆或新建工作树检出 `origin/main`（`b4844e7`），依次执行 `python -m flask --app study init-db`、`python -m pytest -q`、`python tests/e2e_demo.py`，结果与上述一致。

## 6. 接口与对接清单

- **C 提供的接口**：`POST /focus/start`（JSON `{"task_id": 1}`，附 `X-CSRFToken`）、`POST /focus/<id>/stop`、`GET /focus/status`（返回 `active`、`today_seconds`、`today_count`，另附 `today_clock`、`today_date`、`today_sessions`、`server_now`）。
- **C 对 B 的要求**：主页 `{% include 'focus/panel.html' %}` 并传入 `open_tasks`（`[{id, title}]`）；任务完成/改名/删除前调用 `study.focus.has_active_focus_for_task(user_id, task_id)` 拦截专注中的任务；删除有专注历史的任务时软删除。
- **B 对 C 的注意**：`tasks` 表需包含 `id, user_id, title, done, deleted_at` 字段；`focus_sessions.task_id` 逻辑引用 `tasks.id`，未声明数据库外键，便于 C 独立开发。
- **A 对 C 的依赖**：`init_db` 已按 `users.sql` → `tasks.sql`（存在时）→ `focus.sql` 顺序加载；`g.user` 与 `@login_required` 复用 A 的实现；JSON 接口未登录返回 401。
- **CSRF**：应用启用了 `CSRFProtect`，所有 POST 必须携带 `<meta name="csrf-token">` 对应值或面板内 `#focus-csrf-token` 的值作为 `X-CSRFToken` 请求头；登录成功会重置会话，需重新取页面上的令牌。
- **错误码**：未登录 401；CSRF 缺失或请求格式错误 400；任务不存在/不属于本人、结束他人记录 404；已有进行中记录、任务已完成 409。

## 7. Git 提交记录与 D5 统计

C 的实际提交为 `cfcf0f2`（`feat(focus): 实现专注计时、奶蛙反馈与今日统计`，身份 `gcw_GdIktELQ <2934922063@qq.com>`），经 PR #3 合并到 `origin/main`（`b4844e7`）；合入前由 `dbdd6f7` 合并 B 的任务清单并解决面板入口与专注中任务操作的冲突。

D5 汇总在仓库根目录按计划的三条命令统计（开工提交号 `19e2c93`）：

```sh
git log 19e2c93..HEAD --no-merges --format="%h %ad %aN %s" --date=short
git log 19e2c93..HEAD --no-merges --format="作者 %aN" --numstat -- web/
git shortlog -sne --no-merges 19e2c93..HEAD
```

作者别名对应关系：A 梁然 = `radianceded`（开发提交）/ `lr`（GitHub 合并身份）；B JunWoo618 = `cjy`；C 施皓 = `gcw_GdIktELQ`（GitHub 账号 `sloslo-sys`）。

## 8. 常见问题

| 现象 | 原因与处理 |
|---|---|
| 修改模板或 CSS 后页面没变化 | 非 debug 模式下 Flask 会缓存模板，重启服务即可 |
| 报 `400 Bad Request` 且 JSON 请求失败 | 缺少或使用了过期的 CSRF 令牌，刷新页面后从 `#focus-csrf-token` 重新读取并放到 `X-CSRFToken` 头 |
| 报 `no such table: focus_sessions` | 未执行 `python -m flask --app study init-db` |
| 报 `BuildError: Could not build url for endpoint 'focus.static'` | `focus` 蓝图未设置 `static_folder="static"` |
| 计时中「今日累计时长」仍为 0 | 符合「只累计已结束记录」规则，点击「结束专注」后计入 |
| 双击开始只出现一条记录 | `idx_focus_one_active_per_user` 部分唯一索引与 409 冲突处理生效 |
