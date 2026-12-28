-- C：专注记录表
-- started_at / ended_at 均存 UTC ISO-8601 字符串（例如 2026-12-28T06:10:00.000+00:00）
-- task_id 逻辑对应 B 的 tasks.id；本表不声明外键，便于 C 独立开发与测试
CREATE TABLE IF NOT EXISTS focus_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id),
    task_id INTEGER NOT NULL,
    started_at TEXT NOT NULL,
    ended_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_focus_user_ended
    ON focus_sessions(user_id, ended_at);
CREATE INDEX IF NOT EXISTS idx_focus_task
    ON focus_sessions(task_id);

-- 数据库层兜底：同一人同时最多一条进行中的记录，防止并发双击产生两条计时
CREATE UNIQUE INDEX IF NOT EXISTS idx_focus_one_active_per_user
    ON focus_sessions(user_id)
    WHERE ended_at IS NULL;
