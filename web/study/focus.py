"""C：专注计时、奶蛙反馈与今日统计。

路由（与三人协作计划一致）：
- POST /focus/start           JSON {"task_id": 1}，验证任务归属、未完成且未删除
- POST /focus/<id>/stop       只结束本人进行中的记录，重复结束幂等
- GET  /focus/status          返回 active、today_seconds、today_count 及今日明细

时间约定：
1. started_at / ended_at 一律存 UTC ISO-8601 字符串（带 +00:00 偏移）；
2. 按北京时间（UTC+8）的「结束日期」归入当天；
3. 只累计已结束（ended_at 非空）的记录；进行中的记录不计入今日时长；
4. 计时以服务端时间为准，前端仅显示由服务端 started_at 推算的流逝时间；
5. 每人同时仅允许一条 ended_at IS NULL 的记录，由部分唯一索引兜底；
6. stop 使用条件 UPDATE，重复结束不会重复写入或重复计数。
"""

import sqlite3
from datetime import datetime, timedelta, timezone

from flask import Blueprint, g, jsonify, request, session

from .auth import login_required
from .db import get_db

bp = Blueprint("focus", __name__, url_prefix="/focus", static_folder="static")
BEIJING_TZ = timezone(timedelta(hours=8))


@bp.before_request
def require_json_user():
    """本蓝图的接口统一返回 JSON；未登录按计划返回 401，不重定向。"""
    if g.user is None:
        return jsonify({"error": "请先登录"}), 401


@bp.app_context_processor
def inject_focus_state():
    """给模板自动注入面板初始状态；B 未传 open_tasks 时按当前用户查询未完成任务。"""
    if g.get("user") is None:
        return {}
    user_id = g.user["id"]
    open_tasks = []
    try:
        rows = get_db().execute(
            "SELECT id, title FROM tasks "
            "WHERE user_id = ? AND done = 0 AND deleted_at IS NULL ORDER BY id",
            (user_id,),
        ).fetchall()
        open_tasks = [dict(row) for row in rows]
    except sqlite3.OperationalError:
        # B 的 tasks 表尚未合入时，面板仍可正常渲染
        pass
    return {
        "focus_state": {
            **status_payload(user_id),
            "last_feedback": session.pop("last_focus_feedback", None),
        },
        "focus_open_tasks": open_tasks,
    }


def utc_now():
    return datetime.now(timezone.utc)


def utc_now_iso():
    return utc_now().isoformat(timespec="milliseconds")


def parse_utc(value):
    """把 ISO 时间字符串解析为 UTC 感知 datetime。"""
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def beijing_today(now=None):
    return (now or utc_now()).astimezone(BEIJING_TZ).date()


def duration_of(row):
    """单条已结束记录的秒数；出现时钟异常时按 0 处理。"""
    if not row["ended_at"]:
        return 0
    delta = (parse_utc(row["ended_at"]) - parse_utc(row["started_at"])).total_seconds()
    return max(0, int(round(delta)))


def format_clock(seconds):
    """HH:MM:SS 格式，用于面板主计时显示。"""
    seconds = max(0, int(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


def format_human(seconds):
    """中文易读时长，用于奶蛙反馈文案。"""
    seconds = max(0, int(seconds))
    if seconds < 60:
        return f"{seconds} 秒"
    m, s = divmod(seconds, 60)
    if m < 60:
        return f"{m} 分 {s} 秒" if s else f"{m} 分钟"
    h, m = divmod(m, 60)
    return f"{h} 小时 {m} 分" if m else f"{h} 小时"


def day_bounds_utc(day=None):
    """北京时间某天的起止边界，换算为 UTC ISO 字符串（左闭右开）。"""
    day = day or beijing_today()
    start = datetime(day.year, day.month, day.day, tzinfo=BEIJING_TZ).astimezone(timezone.utc)
    end = start + timedelta(days=1)
    return start.isoformat(timespec="milliseconds"), end.isoformat(timespec="milliseconds")


def _session_select():
    """B 的 tasks 表未合入时，用 NULL 占位以保证 C 独立运行不报错。"""
    has_tasks = get_db().execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'tasks'"
    ).fetchone() is not None
    if has_tasks:
        return (
            "SELECT f.*, t.title AS task_title FROM focus_sessions f "
            "LEFT JOIN tasks t ON t.id = f.task_id "
        )
    return "SELECT f.*, NULL AS task_title FROM focus_sessions f "


def get_active_session(user_id):
    """查询某人当前进行中的记录；返回 dict 或 None。"""
    row = get_db().execute(
        _session_select() + "WHERE f.user_id = ? AND f.ended_at IS NULL LIMIT 1",
        (user_id,),
    ).fetchone()
    return dict(row) if row else None


def has_active_focus_for_task(user_id, task_id):
    """供 B 判断某任务是否正在专注中（禁止完成、改名、删除）。"""
    row = get_db().execute(
        "SELECT 1 FROM focus_sessions "
        "WHERE user_id = ? AND task_id = ? AND ended_at IS NULL LIMIT 1",
        (user_id, task_id),
    ).fetchone()
    return row is not None


def daily_stats(user_id, day=None):
    """按北京时间结束日期统计当天已结束的记录。"""
    day = day or beijing_today()
    start_iso, end_iso = day_bounds_utc(day)
    rows = get_db().execute(
        _session_select()
        + "WHERE f.user_id = ? AND f.ended_at IS NOT NULL "
        "  AND f.ended_at >= ? AND f.ended_at < ? "
        "ORDER BY f.ended_at DESC",
        (user_id, start_iso, end_iso),
    ).fetchall()
    sessions = []
    total = 0
    for row in rows:
        secs = duration_of(row)
        total += secs
        sessions.append(
            {
                "id": row["id"],
                "task_id": row["task_id"],
                "task_title": row["task_title"] or "已删除任务",
                "started_at": row["started_at"],
                "ended_at": row["ended_at"],
                "duration_seconds": secs,
                "duration_clock": format_clock(secs),
            }
        )
    return {
        "today_date": day.isoformat(),
        "today_seconds": total,
        "today_clock": format_clock(total),
        "today_count": len(sessions),
        "today_sessions": sessions,
    }


def status_payload(user_id):
    """GET /focus/status 的响应体（server_now 供前端消除本机时钟偏差）。"""
    return {"active": get_active_session(user_id), "server_now": utc_now_iso(), **daily_stats(user_id)}


def build_frog_feedback(duration_seconds, today_count, task_title):
    """根据单次时长与今日完成次数生成奶蛙反馈文案。"""
    secs = max(0, int(duration_seconds))
    human = format_human(secs)
    if secs < 60:
        mood = "tiny"
        title = "奶蛙刚伸了个懒腰"
        message = (
            f"这次陪你专注了 {human}，虽然不长，但你已经认真开始了。"
            "要不要再点一次开始，陪奶蛙多坐一会儿？"
        )
    elif secs < 600:
        mood = "good"
        title = "奶蛙满意地眨了眨眼"
        message = f"完成了 {human} 专注，「{task_title}」稳稳推进了一小步，保持这个节奏～"
    elif secs < 1800:
        mood = "great"
        title = "奶蛙给你鼓掌"
        message = f"{human} 的专注很扎实，今天第 {today_count} 次完成，奶蛙把最嫩的荷叶留给你休息。"
    else:
        mood = "star"
        title = "奶蛙趴在荷叶上打呼噜"
        message = f"连续专注 {human}，今天第 {today_count} 次完成，状态太稳了，记得起身喝口水。"

    if today_count >= 3:
        message += f" 今日累计已完成 {today_count} 次专注，收获满满！"
    return {"mood": mood, "title": title, "message": message}


def start_focus(user_id, task_id):
    """开始计时。返回 (HTTP 状态码, 响应 dict)。"""
    if isinstance(task_id, bool) or not isinstance(task_id, int):
        return 400, {"error": "task_id 必须是整数"}

    db = get_db()
    task = db.execute(
        "SELECT id, title, done FROM tasks WHERE id = ? AND user_id = ? AND deleted_at IS NULL",
        (task_id, user_id),
    ).fetchone()
    if task is None:
        return 404, {"error": "任务不存在或不属于当前用户"}
    if task["done"]:
        return 409, {"error": "该任务已完成，无法开始专注"}

    active = get_active_session(user_id)
    if active is not None:
        return 409, {
            "error": "已有进行中的专注记录，请先结束当前计时",
            "active": active,
        }

    try:
        db.execute(
            "INSERT INTO focus_sessions (user_id, task_id, started_at) VALUES (?, ?, ?)",
            (user_id, task_id, utc_now_iso()),
        )
        db.commit()
    except sqlite3.IntegrityError:
        # 并发双击触发部分唯一索引，视为冲突并按现有记录恢复
        db.rollback()
        return 409, {
            "error": "已有进行中的专注记录，请先结束当前计时",
            "active": get_active_session(user_id),
        }
    return 201, {"message": "已开始专注", **status_payload(user_id)}


def stop_focus(user_id, session_id):
    """结束本人指定的进行中记录。重复结束幂等，返回 (状态码, 响应 dict)。"""
    db = get_db()
    ended_at = utc_now_iso()
    cur = db.execute(
        "UPDATE focus_sessions SET ended_at = ? "
        "WHERE id = ? AND user_id = ? AND ended_at IS NULL",
        (ended_at, session_id, user_id),
    )
    db.commit()

    if cur.rowcount == 1:
        row = db.execute(
            _session_select() + "WHERE f.id = ?",
            (session_id,),
        ).fetchone()
        secs = duration_of(row)
        current = status_payload(user_id)
        feedback = build_frog_feedback(
            secs, current["today_count"], row["task_title"] or "任务"
        )
        return 200, {
            "message": "专注已结束",
            "already_stopped": False,
            "session": {
                "id": row["id"],
                "task_id": row["task_id"],
                "task_title": row["task_title"],
                "started_at": row["started_at"],
                "ended_at": row["ended_at"],
                "duration_seconds": secs,
            },
            "duration_seconds": secs,
            "feedback": feedback,
            **current,
        }

    # 未更新到行：区分「本人已结束过」与「查不到本人数据」
    own_row = db.execute(
        _session_select() + "WHERE f.id = ? AND f.user_id = ?",
        (session_id, user_id),
    ).fetchone()
    if own_row is None:
        return 404, {"error": "专注记录不存在或不属于当前用户"}

    secs = duration_of(own_row)
    return 200, {
        "message": "该记录此前已结束，未重复计入",
        "already_stopped": True,
        "session": {
            "id": own_row["id"],
            "task_id": own_row["task_id"],
            "task_title": own_row["task_title"],
            "started_at": own_row["started_at"],
            "ended_at": own_row["ended_at"],
            "duration_seconds": secs,
        },
        "duration_seconds": secs,
        "feedback": None,
        **status_payload(user_id),
    }


@bp.get("/status")
@login_required
def status():
    return jsonify(status_payload(g.user["id"]))


@bp.post("/start")
@login_required
def start():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "请求体必须是 JSON 对象"}), 400
    code, payload = start_focus(g.user["id"], data.get("task_id"))
    return jsonify(payload), code


@bp.post("/<int:session_id>/stop")
@login_required
def stop(session_id):
    code, payload = stop_focus(g.user["id"], session_id)
    if code == 200 and not payload.get("already_stopped"):
        session["last_focus_feedback"] = payload["feedback"]
    return jsonify(payload), code
