/* C：专注面板局部脚本。无第三方依赖，计时以服务端 started_at 为准。 */
(function () {
  "use strict";

  const panel = document.getElementById("focus-panel");
  if (!panel) return;

  const $ = (id) => document.getElementById(id);
  const els = {
    stage: $("frog-stage"),
    bubble: $("frog-bubble"),
    timer: $("focus-timer"),
    activeTask: $("focus-active-task"),
    select: $("focus-task-select"),
    csrf: $("focus-csrf-token"),
    startBtn: $("focus-start-btn"),
    stopBtn: $("focus-stop-btn"),
    notice: $("focus-notice"),
    todayClock: $("today-clock"),
    todayCount: $("today-count"),
    todayDate: $("today-date"),
    feedback: $("focus-feedback"),
    feedbackTitle: $("feedback-title"),
    feedbackMessage: $("feedback-message"),
    feedbackDuration: $("feedback-duration"),
    history: $("focus-history"),
  };

  let active = null;
  let serverOffsetMs = 0;
  let busy = false;
  let tickTimer = null;

  function pad(n) {
    return String(n).padStart(2, "0");
  }

  function formatClock(totalSeconds) {
    const s = Math.max(0, Math.floor(totalSeconds));
    const h = Math.floor(s / 3600);
    const m = Math.floor((s % 3600) / 60);
    return pad(h) + ":" + pad(m) + ":" + pad(s % 60);
  }

  function setNotice(text, kind) {
    els.notice.textContent = text || "";
    els.notice.className = "fp-notice" + (kind ? " is-" + kind : "");
  }

  function setMood(mood, bubble) {
    els.stage.dataset.mood = mood;
    if (bubble) els.bubble.textContent = bubble;
  }

  function setServerNow(serverNow) {
    if (serverNow) {
      const serverMs = Date.parse(serverNow.replace("Z", "+00:00"));
      if (!Number.isNaN(serverMs)) serverOffsetMs = serverMs - Date.now();
    }
  }

  function elapsedSeconds() {
    if (!active || !active.started_at) return 0;
    const startMs = Date.parse(active.started_at.replace("Z", "+00:00"));
    if (Number.isNaN(startMs)) return 0;
    return Math.max(0, Math.floor((Date.now() + serverOffsetMs - startMs) / 1000));
  }

  function startTicking() {
    stopTicking();
    const tick = () => {
      els.timer.textContent = formatClock(elapsedSeconds());
    };
    tick();
    tickTimer = window.setInterval(tick, 1000);
  }

  function stopTicking() {
    if (tickTimer !== null) {
      window.clearInterval(tickTimer);
      tickTimer = null;
    }
  }

  function renderFeedback(fb, durationSeconds) {
    if (!fb) return;
    els.feedback.dataset.mood = fb.mood || "idle";
    els.feedbackTitle.textContent = fb.title || "";
    els.feedbackMessage.textContent = fb.message || "";
    els.feedbackDuration.textContent =
      typeof durationSeconds === "number" ? "本次 " + formatClock(durationSeconds) : "";
    els.feedback.classList.remove("hidden");
    setMood("happy", "这次专注完成啦，奶蛙为你高兴！");
  }

  function renderHistory(sessions) {
    els.history.textContent = "";
    const list = Array.isArray(sessions) ? sessions : [];
    if (list.length === 0) {
      const li = document.createElement("li");
      li.className = "fp-h-empty";
      li.textContent = "今天还没有已结束的专注记录";
      els.history.appendChild(li);
      return;
    }
    list.forEach((item) => {
      const li = document.createElement("li");
      const name = document.createElement("span");
      name.className = "fp-h-task";
      name.textContent = item.task_title || "已删除任务";
      const dur = document.createElement("span");
      dur.className = "fp-h-time";
      dur.textContent = item.duration_clock || formatClock(item.duration_seconds || 0);
      li.appendChild(name);
      li.appendChild(dur);
      els.history.appendChild(li);
    });
  }

  function markTaskList(activeTaskId) {
    document.querySelectorAll(".task-item").forEach((item) => {
      const id = Number(item.dataset.taskId);
      const isActive = activeTaskId !== null && activeTaskId !== undefined && id === Number(activeTaskId);
      item.classList.toggle("task-active", isActive);
      item.querySelectorAll(".check-btn, .task-rename input, .task-rename button, .task-delete button")
        .forEach((ctrl) => { ctrl.disabled = isActive; });

      const oldPill = item.querySelector(".fp-active-pill");
      if (isActive && !oldPill) {
        const pill = document.createElement("span");
        pill.className = "pill pill-active fp-active-pill";
        pill.textContent = "专注中";
        const meta = item.querySelector(".task-meta");
        if (meta) meta.prepend(pill);
      } else if (!isActive && oldPill) {
        oldPill.remove();
      }
    });
  }

  function renderState(data) {
    if (!data || typeof data !== "object") return;
    setServerNow(data.server_now);
    active = data.active || null;

    if (data.today_date) els.todayDate.textContent = data.today_date;
    els.todayClock.textContent = data.today_clock || formatClock(data.today_seconds || 0);
    els.todayCount.textContent = (data.today_count || 0) + " 次";
    renderHistory(data.today_sessions);

    if (active) {
      panel.classList.add("is-running");
      setMood("focus", "奶蛙正陪你专注，别急着停下来哦～");
      els.activeTask.textContent = "正在专注：" + (active.task_title || "任务 #" + active.task_id);
      if (active.task_id) els.select.value = String(active.task_id);
      els.select.disabled = true;
      els.startBtn.classList.add("hidden");
      els.stopBtn.classList.remove("hidden");
      els.stopBtn.dataset.sessionId = String(active.id);
      els.stopBtn.disabled = false;
      markTaskList(active.task_id);
      startTicking();
    } else {
      panel.classList.remove("is-running");
      stopTicking();
      els.timer.textContent = "00:00:00";
      els.activeTask.textContent = "当前未开始计时";
      els.select.disabled = els.select.options.length === 0;
      els.startBtn.classList.remove("hidden");
      els.startBtn.disabled = els.select.options.length === 0;
      els.stopBtn.classList.add("hidden");
      els.stopBtn.disabled = true;
      els.stopBtn.dataset.sessionId = "";
      markTaskList(null);
      if (els.stage.dataset.mood === "focus") {
        setMood("idle", "选一个未完成任务，让奶蛙陪你开始吧～");
      }
    }
  }

  async function postJson(url, body) {
    const headers = { "Content-Type": "application/json" };
    const token = els.csrf ? els.csrf.value : "";
    if (token) headers["X-CSRFToken"] = token;
    const resp = await fetch(url, {
      method: "POST",
      headers: headers,
      body: JSON.stringify(body || {}),
    });
    let data = {};
    try {
      data = await resp.json();
    } catch (_) {
      data = resp.status === 400
        ? { error: "安全令牌已失效，请刷新页面后重试" }
        : { error: "服务返回格式异常" };
    }
    return { ok: resp.ok, status: resp.status, data: data };
  }

  async function syncStatus() {
    try {
      const resp = await fetch(panel.dataset.statusUrl, { cache: "no-store" });
      if (resp.ok) renderState(await resp.json());
    } catch (_) {
      setNotice("无法连接服务端，请检查网络后刷新。", "error");
    }
  }

  els.startBtn.addEventListener("click", async () => {
    if (busy) return;
    const taskId = Number(els.select.value);
    if (!taskId) {
      setNotice("请先添加一个未完成任务。", "error");
      return;
    }
    busy = true;
    els.startBtn.disabled = true;
    setNotice("正在开始计时…");
    try {
      const res = await postJson(panel.dataset.startUrl, { task_id: taskId });
      if (res.ok) {
        renderState(res.data);
        setNotice("已开始专注，奶蛙陪你一起！", "ok");
      } else {
        if (res.data.active) renderState(res.data);
        setNotice(res.data.error || "开始专注失败", "error");
      }
    } catch (_) {
      setNotice("网络异常，请重试。", "error");
    } finally {
      busy = false;
      if (!active) els.startBtn.disabled = els.select.options.length === 0;
    }
  });

  els.stopBtn.addEventListener("click", async () => {
    if (busy) return;
    const sessionId = Number(els.stopBtn.dataset.sessionId);
    if (!sessionId) {
      setNotice("计时状态已过期，正在同步…", "error");
      syncStatus();
      return;
    }
    busy = true;
    els.stopBtn.disabled = true;
    setNotice("正在结束计时…");
    try {
      const res = await postJson("/focus/" + sessionId + "/stop", {});
      if (res.ok) {
        renderState(res.data);
        if (res.data.feedback) {
          renderFeedback(res.data.feedback, res.data.duration_seconds);
          setNotice(res.data.already_stopped ? "该记录此前已结束，未重复计入" : "本次专注已计入今日统计", "ok");
        } else {
          setNotice(res.data.message || "该记录此前已结束，未重复计入", "ok");
        }
      } else {
        setNotice(res.data.error || "结束专注失败", "error");
        syncStatus();
      }
    } catch (_) {
      setNotice("网络异常，请重试。", "error");
    } finally {
      busy = false;
      if (active) els.stopBtn.disabled = false;
    }
  });

  // 页面加载即从服务端恢复计时状态，实现刷新不丢记录
  syncStatus();
})();
