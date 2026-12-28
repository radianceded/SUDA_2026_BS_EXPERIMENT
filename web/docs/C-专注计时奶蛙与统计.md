# C · 专注计时、奶蛙与统计

## 1. 负责范围与交付文件

按《奶蛙自习室-三人协作计划》与 A 在 `web/README.md` 中约定的模块接入方式，C 负责 `focus` 蓝图、专注记录表、独立面板模板、局部 JS 与样式，以及计时流程、统计规则、路由、操作说明和验收材料。

| 文件 | 内容 |
|---|---|
| `study/focus.sql` | `focus_sessions` 表、普通索引、每人单条进行中记录的部分唯一索引 |
| `study/focus.py` | `focus` 蓝图（含 `/focus` 静态目录）、3 个路由、状态注入、核心计时与统计逻辑、`has_active_focus_for_task` 辅助函数 |
| `study/templates/focus/panel.html` | 独立专注面板：奶蛙 SVG、计时器、任务选择、开始/结束按钮、今日统计、反馈卡、今日记录 |
| `study/static/focus.css` | 面板局部样式，选择器限定在 `.focus-panel` 内 |
| `study/static/focus.js` | 计时显示与时钟偏差校正、刷新恢复、携带 CSRF 头的请求、任务列表状态联动 |
| `tests/test_focus.py` | 10 项 C 的 pytest 自动化测试 |
| `tests/e2e_demo.py` | 真实浏览器端到端演示验收与截图脚本 |
| `docs/C-专注计时奶蛙与统计.md`、`docs/C-操作引导.md` | C 的报告章节与操作引导 |
| `docs/screenshots/01-计时前.png`、`02-计时中.png`、`03-计时后.png` | 计时前、计时中、计时后截图 |

按 A 的模块接入说明，另有三处最小接线：`study/__init__.py` 注册 `focus.bp`、`study/db.py` 的 `init_db` 按 `users.sql` → `tasks.sql`（若存在）→ `focus.sql` 顺序建表、`study/templates/index.html` 增加一行 `{% include 'focus/panel.html' %}`。C 独立开发阶段未改动 A 的账号逻辑与 B 的任务文件；与 B 合入 `main` 后，主页改由 B 的 `tasks.index` 提供，面板入口与 JS 选择器按 B 的真实 DOM 完成联调（详见第 7 节）。

## 2. 计时流程

状态流：`空闲（active=null）` → `开始专注（POST /focus/start，201）` → `计时中（active 含 id、task_id、started_at）` → `结束专注（POST /focus/<id>/stop，200）` → `空闲并生成奶蛙反馈`。

1. 页面加载：B 的主页 `{% include 'focus/panel.html' %}` 并传入 `open_tasks`（每项含 `id`、`title`）；若 B 尚未合入，C 的上下文处理器按当前用户从 `tasks` 表查询未完成任务作为回退。`focus_state` 由蓝图自动注入，`focus.js` 再请求 `GET /focus/status` 做一次同步，实现刷新恢复。
2. 认证与 CSRF：C 的路由装饰器下使用 A 的 `@login_required`；蓝图前置钩子对未登录请求统一返回 `401` JSON，避免重定向。模板内提供 `csrf_token()` 隐藏字段，JS 以 `X-CSRFToken` 请求头提交，符合应用级 `CSRFProtect` 要求，令牌失效返回 `400` 并提示刷新。
3. 开始：前端选择未完成任务并发送 `POST /focus/start`，JSON 体为 `{"task_id": 1}`。后端依次校验登录、任务归属、任务未完成且未软删除、当前用户无进行中记录；通过后写入 `started_at = utc_now()` 并返回 `201` 与最新状态。数据库部分唯一索引 `idx_focus_one_active_per_user` 兜底并发双击。
4. 计时中：前端用服务端 `server_now` 与本机 `Date.now()` 的差值校正时钟偏差，按 `(校正后当前时间 − started_at)` 每秒刷新 `HH:MM:SS`。服务端只保存起止时间，不依赖前端上报时长；进行中的记录**不进入**今日累计。
5. 结束：`POST /focus/<id>/stop` 执行条件更新 `UPDATE focus_sessions SET ended_at = ? WHERE id = ? AND user_id = ? AND ended_at IS NULL`。更新命中 1 行时计算秒数、统计今日成果并生成奶蛙反馈；未命中时区分「本人已结束过」与「不属于本人」，前者返回 `already_stopped: true` 且不重复计数，后者返回 `404`。
6. 反馈与联动：反馈写入响应的 `feedback` 字段并暂存 Flask session，用于结束后的页面刷新展示；前端更新今日时长、完成次数、今日记录列表，并解除该任务在左侧列表的「专注中」禁用状态。

## 3. 统计规则

- **存储**：`started_at`、`ended_at` 均保存带 `+00:00` 偏移的 UTC ISO-8601 字符串，精确到毫秒，例如 `2026-12-28T06:10:00.000+00:00`。
- **归日**：将 `ended_at` 换算为北京时间（UTC+8）日期，即按「结束日期」归入当天；先算出北京时间当天 00:00:00 与次日 00:00:00 对应的 UTC 左闭右开区间，再按该区间筛选已结束记录。
- **口径**：只累计 `ended_at IS NOT NULL` 的记录。`today_seconds` 为当日各条已结束记录 `(ended_at − started_at)` 秒数之和（四舍五入到秒、异常时钟按 0 处理），`today_count` 为当日已结束记录条数；`today_clock` 为 `HH:MM:SS` 展示值，`today_sessions` 为当日明细（含任务标题、时长）。
- **并发与幂等**：每人同时最多一条 `ended_at IS NULL` 记录（部分唯一索引）；结束采用带 `ended_at IS NULL` 条件的原子 UPDATE，重复结束不会新增记录也不会重复累加。
- **数据归属**：所有查询与更新均带 `user_id = g.user["id"]`。开始任务时不属于本人或任务不存在返回 `404`；结束他人记录返回 `404`；已有进行中记录、任务已完成返回 `409`；未登录的 JSON 请求返回 `401`；请求体非 JSON 或 `task_id` 非整数返回 `400`。

## 4. 专注路由

| 方法与路径 | 请求 | 成功响应 | 主要错误 |
|---|---|---|---|
| `POST /focus/start` | JSON `{"task_id": 1}` + `X-CSRFToken` | `201`：`message`、`active`（含 `id`、`task_id`、`started_at`、`task_title`）、`server_now`、当日统计 | `400` 格式或 CSRF 错误；`401` 未登录；`404` 任务不存在/不属于本人；`409` 任务已完成或已有进行中记录（附 `active` 供前端恢复） |
| `POST /focus/<id>/stop` | 无 body + `X-CSRFToken` | `200`：`message`、`already_stopped`、`session`、`duration_seconds`、`feedback`、`active: null`、当日统计 | `400` CSRF 错误；`401` 未登录；`404` 记录不存在或不属于本人；重复结束返回 `200` 且 `already_stopped: true`，不重复计数 |
| `GET /focus/status` | 无 | `200`：`active`（`null` 或含 `id`、`task_id`、`started_at`）、`today_seconds`、`today_count`、`today_clock`、`today_date`、`today_sessions`、`server_now` | `401` 未登录 |

奶蛙反馈按单次时长分档：小于 60 秒「奶蛙刚伸了个懒腰」、60～599 秒「奶蛙满意地眨了眨眼」、600～1799 秒「奶蛙给你鼓掌」、1800 秒及以上「奶蛙趴在荷叶上打呼噜」；今日完成次数达到 3 次时追加累计鼓励语。前端据此切换奶蛙表情（`idle` / `focus` / `happy`）。

## 5. 操作说明

1. 登录后在右侧「专注计时」面板的「选择任务」下拉框中选中一个未完成任务，点击「开始专注」。
2. 计时过程中刷新页面，计时状态按服务端记录自动恢复；今日累计时长仍为 `00:00:00`（只统计已结束记录）。
3. 点击「结束专注」结束计时；面板显示本次时长、奶蛙反馈、今日累计时长、完成次数与今日专注记录。
4. 结束后到左侧任务列表勾选该任务完成，即完成一次「任务 → 专注 → 完成」闭环。

## 6. 测试结果

### 6.1 pytest 单元测试

命令（在 `web/` 目录）：`python -m pytest -q`。在 A、B、C 三方代码全部合入后的 `origin/main`（`b4844e7`）以及全新目录中实测 **31 passed**：A 的 `test_auth.py` 5 项、B 的 `test_tasks.py` 9 项、C 的 `test_focus.py` 10 项、D4 轮换验收 `test_acceptance.py` 2 项，全部通过。C 的 10 项用例如下：

| 用例 | 验证内容 | 结果 |
|---|---|---|
| `test_status_requires_login` | 未登录访问状态/开始接口返回 401 | 通过 |
| `test_missing_csrf_rejected` | JSON 请求缺少 `X-CSRFToken` 返回 400 | 通过 |
| `test_start_validates_ownership_and_state` | 跨账号/不存在任务 404、已完成任务 409、参数错误 400、重复开始 409 且仅一条进行中记录 | 通过 |
| `test_ten_seconds_flow_stats_and_frog_feedback` | 10 秒计时后 `today_seconds=10`、`today_count=1`、奶蛙反馈非空、进行中不提前累计 | 通过 |
| `test_double_stop_not_counted_twice` | 连续结束两次仍只有 1 条已结束记录、`today_seconds=10` | 通过 |
| `test_refresh_recovery_and_feedback_on_page` | 刷新后主页含 `data-session-id` 与正在专注任务，结束反馈在刷新后展示一次 | 通过 |
| `test_cross_account_stop_forbidden` | 另一账号结束他人记录返回 404，本人记录不受影响 | 通过 |
| `test_beijing_day_boundary_and_only_ended` | 北京时间零点前后各 10 秒只计入当天，进行中记录不计入 | 通过 |
| `test_focus_blocks_task_operations_until_stopped` | `has_active_focus_for_task` 在专注中为 True、结束后为 False | 通过 |
| `test_soft_deleted_task_keeps_history` | 有专注记录的任务软删除后统计与任务标题仍保留 | 通过 |

### 6.2 浏览器端到端验收

命令（在 `web/` 目录）：`python tests/e2e_demo.py`。脚本自建临时数据库并在 5051 端口启动独立服务，实测输出：

- 注册登录「同学一」，建「复习 B/S」「整理笔记」，今日 `00:00:00 / 0 次`；
- 选中「复习 B/S」开始专注，约 5 秒时刷新页面，计时按服务端恢复；
- 计时约 10 秒（截图 `02-计时中.png` 显示 `00:00:11`，此时今日累计仍为 `00:00:00`）；
- 结束专注并连续再结束一次：今日累计 `00:00:11`、`1 次`、今日记录 1 条，奶蛙反馈「奶蛙刚伸了个懒腰」，第二次返回 `already_stopped: true`；
- 刷新页面反馈与统计仍在；退出后注册「同学二」，今日统计归零；前端无 JS 异常。

### 6.3 截图

- 计时前：`docs/screenshots/01-计时前.png`（任务已建、今日 `00:00:00 / 0 次`、奶蛙待机）
- 计时中：`docs/screenshots/02-计时中.png`（奶蛙专注表情、计时 `00:00:11`、今日累计仍为 0）
- 计时后：`docs/screenshots/03-计时后.png`（今日 `00:00:11 / 1 次`、奶蛙高兴表情与反馈卡片、今日专注记录 1 条）

### 6.4 C 验收 B 与 D5 全新目录复跑

- **C 验收 B（计划 5.1）**：在合并后的 `origin/main`（`b4844e7`）上以真实浏览器执行：注册登录 → 新建 `Task-A`、`Task-B` → 完成 `Task-A` → 刷新 → `#focus-task-select` 选项仅剩 `['Task-B']`，**PASS**。
- **D5 全新目录复跑**：从团队仓库新建独立工作树检出 `origin/main`（`b4844e7`），依次执行 `python -m flask --app study init-db`、`python -m pytest -q`、`python tests/e2e_demo.py`。结果：`Database initialized.`、`31 passed in 16.10s`、端到端 8 步全部通过且无前端 JS 异常，随后移除临时工作树。说明项目在干净目录中无需额外手工配置即可复现。

## 7. 与队友的对接说明

- 对 B：主页由 `tasks.index` 提供，在 `<aside class="focus">` 中 `{% include 'focus/panel.html' %}`，任务通过 `open_tasks` 传入；面板自带 CSS/JS 与 `focus_state` 注入，B 无需改 `<head>`。B 的任务操作调用 `study.focus.has_active_focus_for_task(user_id, task_id)` 阻止专注中改名/完成/删除，删除有历史记录的任务时用软删除。合并后 `focus.js` 的任务联动选择器已适配 B 的实际 DOM（`.task[data-task-id]`、`.rename input, button`、`.actions`），「开始专注」按钮的禁用条件也随动态任务选项调整为 `!els.select.value`。
- 对 A：`study/__init__.py` 同时注册 `tasks.bp` 与 `focus.bp`；`db.init_db()` 按 `users.sql` → `tasks.sql` → `focus.sql` 顺序建表，在 `tasks.sql` 尚未存在的阶段自动跳过；A 的 `g.user` 与 `@login_required` 直接复用；C 的 JSON 接口未登录返回 401。
- 冲突与合并：C 的 `feat/focus` 合入 `main` 前先合并了 B 的主页与任务清单（合并提交 `dbdd6f7`），解决 `index.html` 面板入口与专注中任务操作两处冲突；随后通过 PR #3 合并到 `origin/main`（`b4844e7`），全量 31 项测试通过。
- 验收分工：B 验收 A（账号切换）；C 验收 B（两个任务、完成一个，专注面板只能选另一个）；A 验收 C（计时 10 秒、中途刷新、结束两次仍一条完成记录）。

## 8. 个人总结

C 部分按约定接口完成了服务端计时、幂等结束、刷新恢复、北京时间当日统计与奶蛙反馈，并通过部分唯一索引和条件 UPDATE 处理双击与跨账号结束两类边界。开发过程中将时间计算统一放在服务端，前端只依据 `server_now` 修正显示，避免客户端时钟不一致导致统计偏差；在 B 的任务模块合入前，查询层用 `sqlite_master` 判断 `tasks` 表是否存在，使 C 可独立运行且不破坏 A 的账号测试；面板模板与样式脚本保持自包含，B 只需一行 include 即可接入。后续若扩展倒计时、商店或排行榜，可在 `focus_sessions` 基础上追加字段与路由，不影响现有计时与统计口径。

## 9. AI 使用说明（估算）

| 使用范围 | 工具与模型 | 介入比例与依据 |
|---|---|---|
| C 的代码实现（蓝图、SQL、模板、CSS/JS）、pytest 用例与浏览器端到端脚本、本报告与操作引导 | WorkBuddy（Tencent Hunyuan Hy） | 约 85% 的代码与文档由 AI 起草；依据为交付文件总行数中由 AI 生成的比例 |
| 接口边界确认、本地执行 pytest 与浏览器验收、截图核对与缺陷修正（静态目录端点、`tasks` 表缺失兼容、CSRF 令牌刷新、结束刷新后奶蛙表情）、与 B 合入后的冲突解决和 DOM 联调、C 验收 B 的 5.1 用例与 D5 全新目录复跑 | 人工主导验证，AI 辅助定位与改写 | 约 15% 为人工设计与验收；依据为手工执行的验证步骤与最终核对清单 |
