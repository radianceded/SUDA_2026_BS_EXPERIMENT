# 奶蛙自习室 · Web 开发说明

[返回项目首页](../README.md) · [专注模块操作引导](docs/C-操作引导.md) · [计时与统计设计](docs/C-专注计时奶蛙与统计.md)

## 开发环境

使用 Python 3.11。下面的命令都从 `web/` 目录执行，请保留仓库根目录的 [Assets](../Assets/) 文件夹。登录页和首页通过 `/frog.png` 读取其中的 `idle-00.png`。

第一次运行时创建并激活虚拟环境。已按[首页说明](../README.md#快速启动)创建过 `.venv` 的话，只需激活。

| 系统 | 创建 | 激活 |
| --- | --- | --- |
| Windows PowerShell | `python -m venv .venv` | `.\.venv\Scripts\Activate.ps1` |
| macOS / Linux | `python3 -m venv .venv` | `source .venv/bin/activate` |

如果 PowerShell 限制脚本执行，可跳过激活，将后续命令中的 `python` 换成 `.\.venv\Scripts\python.exe`。

```sh
python -m pip install -r requirements-dev.txt
python -m flask --app study init-db
python -m flask --app study run
```

打开 [注册页](http://127.0.0.1:5000/register)。用户名去掉首尾空白后为 1 至 32 个字符，密码为 8 至 128 个字符。注册成功后自动进入任务主页。按 Ctrl+C 停止本地服务。

## 请求如何处理

[create_app](study/__init__.py) 注册账号、任务和专注三个蓝图。[db.py](study/db.py) 按请求创建 SQLite 连接，开启外键检查，在请求结束时关闭连接。页面使用 Jinja2 渲染，计时面板由 [focus.js](study/static/focus.js) 请求 JSON 并更新。

| 模块 | 方法和路径 | 行为 |
| --- | --- | --- |
| [账号](study/auth.py) | `GET` 或 `POST`，路径为 `/register` 和 `/login` | GET 展示表单，POST 提交用户名和密码 |
| 账号 | `POST /logout` | 清空会话并跳转至登录页 |
| [任务](study/tasks.py) | `GET /`、`GET /?filter=open` | 查看全部任务或只看未完成任务 |
| 任务 | `POST /tasks` | 新建任务，表单字段 `title` 去掉首尾空白后为 1 至 200 个字符 |
| 任务 | `POST /tasks/<task_id>/rename` | 用表单字段 `title` 修改任务名 |
| 任务 | `POST /tasks/<task_id>/toggle` | 完成或恢复任务 |
| 任务 | `POST /tasks/<task_id>/delete` | 删除任务，有专注历史时保留关联记录 |
| [专注](study/focus.py) | `POST /focus/start` | 发送 JSON `{"task_id": 1}`，成功返回 201 |
| 专注 | `GET /focus/status` | 返回当前计时、服务器时间、今日时长、次数和明细 |
| 专注 | `POST /focus/<session_id>/stop` | 结束指定的专注记录，重复请求返回 `already_stopped: true` |

开始计时用任务编号 `task_id`，结束计时用返回值中的专注记录编号 `active.id`。同一个任务可以对应多条专注记录。

- 登录后，服务端根据会话中的用户编号加载 `g.user`，按用户查询任务与专注记录。未登录访问主页会跳转到登录页，访问 `GET /focus/status` 会返回 401。
- POST 请求需要 CSRF 令牌。表单提交隐藏字段 `csrf_token`，专注面板从 [panel.html](study/templates/focus/panel.html) 的 `#focus-csrf-token` 读取令牌，写入 `X-CSRFToken` 请求头。
- 开始计时时，任务不存在或属于其他账号返回 404。任务已完成或用户已有计时正在进行时返回 409。

## 数据与统计

`init-db` 按顺序执行三份建表脚本。重复运行会保留已有数据，但不会迁移旧表结构。

| 表 | 存储内容与约束 |
| --- | --- |
| [users](study/users.sql) | 用户名唯一，密码由 Werkzeug 哈希后保存 |
| [tasks](study/tasks.sql) | 用 `user_id` 区分归属，`done` 表示是否完成。有计时历史的任务删除时只写入 `deleted_at` |
| [focus_sessions](study/focus.sql) | 每条记录关联用户和任务。部分唯一索引限制每位用户最多有一条 `ended_at` 为空的记录 |

计时以服务端保存的 UTC 时间为准。刷新后，前端根据开始时间和服务器时间恢复显示。今日统计只累加已结束的记录，按**北京时间的结束日期**归属。比如 23:58 开始、次日 00:03 结束，5 分钟全部计入次日。

默认数据库是 `instance/study.sqlite`。未设置环境变量 `SECRET_KEY` 时，应用会在本地生成 `instance/secret.key`。请勿提交数据库和密钥。Flask 开发服务器只用于本地运行。

## 测试与验收

安装 `requirements-dev.txt` 后即可运行 pytest。测试使用临时数据库，不需要提前启动服务。

```sh
python -m pytest -q
python -m flask --app study routes
```

[账号测试](tests/test_auth.py)、[任务测试](tests/test_tasks.py)、[计时测试](tests/test_focus.py) 和 [跨模块验收](tests/test_acceptance.py) 覆盖账号隔离、任务状态切换、计时恢复、重复结束等场景。第二条命令可列出完整路由，包括静态资源路径。

### 可选的浏览器测试

[端到端脚本](tests/e2e_demo.py) 需要额外安装 Playwright 和 Chromium。脚本自行启动 `127.0.0.1:5051`，需要该端口空闲。

> 脚本每次都会重建 `instance/e2e_demo.sqlite`，并覆盖 [docs/screenshots](docs/screenshots/) 中的 `01-计时前.png`、`02-计时中.png`、`03-计时后.png`。如需保留旧截图，请先备份。

```sh
python -m pip install playwright
python -m playwright install chromium
python tests/e2e_demo.py
```

脚本注册两个测试账号，验证计时中途刷新、重复结束只计一次，以及账号切换后记录互相隔离。

## 实验记录

在仓库根目录运行以下命令，按作者查看 Web 实验开始以来的非合并提交和各文件增删行数。统计代码量时可将路径限定为 `web/study/` 和 `web/tests/`。

```sh
git log 19e2c93..HEAD --no-merges --format="%h %aN %s" --numstat -- web/
```

账号模块使用 OpenAI Codex 辅助规划、编写代码、测试与整理文档。
