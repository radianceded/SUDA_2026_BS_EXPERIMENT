# 奶蛙自习室 · Web 端

在仓库的 web 目录运行。使用 Python 3.11，保留上级 Assets 目录供登录页读取奶蛙图片。桌宠客户端独立运行。

## 本地启动

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python -m flask --app study init-db
python -m flask --app study run
```

macOS / Linux 用 `source .venv/bin/activate` 激活环境。需要时将 python 换为 python3。Windows 若无法激活，可直接用 `.\.venv\Scripts\python.exe` 执行后续命令。

打开 http://127.0.0.1:5000/register ，注册「同学一」，退出后另开隐私窗口注册「同学二」，密码各自设置为 8–128 个字符。注册成功自动登录。分别登录两个账号，检查首页显示对应用户名。当前首页仅用于验证登录，任务和专注功能由后续 PR 接入。

运行 `python -m pytest -q` 执行测试。每个测试使用临时数据库。运行 `python -m flask --app study routes` 查看路由表。

## 架构与数据

- study/__init__.py 的 create_app 负责配置、CSRF、数据库命令和蓝图注册。
- study/db.py 按请求提供 SQLite 连接，启用外键，结束时关闭连接。写入时使用 `with get_db() as db:` 管理事务，并使用 SQL 参数绑定。
- study/users.sql 定义 users 表。id 是自增主键，username 去除首尾空白后唯一，password_hash 存放 Werkzeug 生成的密码哈希。init-db 可重复执行，保留已有数据，不做表结构迁移。
- study/auth.py 从签名会话读取 user_id，查询 id 和 username 放入 g.user。study/templates 和 study/static 分别放模板和样式。
- instance/ 下的 study.sqlite 和自动生成的 secret.key 仅供本地使用，禁止提交。部署时设置随机且稳定的 SECRET_KEY 环境变量，使用 HTTPS 和安全 Cookie，勿使用开发服务器对外服务。

| 方法 | 路径 | 功能 |
| --- | --- | --- |
| GET、POST | /register | 注册，用户名 1–32 个字符 |
| GET、POST | /login | 登录，失败返回 400 |
| POST | /logout | 清空会话并跳转登录页 |
| GET | / | 受保护首页，未登录跳转 /login |
| GET | /frog.png | 读取仓库 Assets/idle-00.png，授权见 Assets/LICENSE 和 NOTICE.md |

## 模块接入

1. B 在 study/tasks.py 定义蓝图，替换 auth.py 中的临时 index 路由，保留首页路径 / 和退出表单。在 index.html 中给 C 的 focus/panel.html 传入 open_tasks，每项含 id 和 title。
2. C 在 study/focus.py 定义蓝图，提供 POST /focus/start、POST /focus/<id>/stop 和 GET /focus/status。每个业务视图在路由装饰器下加 `@login_required`（从 .auth 导入）。B、C 均须按 g.user["id"] 限定数据归属。
3. 新蓝图在 create_app 注册。将 tasks.sql、focus.sql 放在 study/，在 db.init_db 中按 users、tasks、focus 顺序执行建表脚本。各模块合入时一并接入对应脚本。
4. POST 表单参考 credentials.html 中的 csrf_token。JSON 请求在模板写入 `<meta name="csrf-token" content="{{ csrf_token() }}">`，JS 读取 content 作为 X-CSRFToken 请求头。令牌失效返回 400，刷新页面后再提交。

## 实验记录

本次使用 OpenAI Codex 辅助拟定分工、编写账号模块、测试与文档并执行本地测试。提交报告时请按实际使用记录补充具体模型和介入比例。按作者统计本项目变动可运行 `git log 19e2c93..HEAD --no-merges --format="%h %aN %s" --numstat -- web/`（仓库根目录）。
