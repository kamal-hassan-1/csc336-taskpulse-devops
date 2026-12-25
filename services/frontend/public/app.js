(() => {
  const TOKEN_KEY = "taskpulse_token";
  let state = {
    token: localStorage.getItem(TOKEN_KEY) || "",
    user: null,
    tasks: [],
    pendingDeleteId: null,
    toastTimer: null,
  };

  const $ = (id) => document.getElementById(id);

  // Graceful fallback for light dismiss on browsers lacking dialog.closedBy
  if (!("closedBy" in HTMLDialogElement.prototype)) {
    const outside = (e, dialog) => {
      const r = dialog.getBoundingClientRect();
      return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
    };
    for (const dialog of document.querySelectorAll('dialog[closedby="any"]')) {
      let pressedOutside = false;
      dialog.addEventListener("pointerdown", (e) => {
        pressedOutside = outside(e, dialog);
      });
      dialog.addEventListener("pointerup", (e) => {
        if (pressedOutside && outside(e, dialog)) dialog.close();
      });
    }
  }

  function showToast(message, isError = false) {
    const popover = $("toast-popover");
    const msgEl = $("toast-message");
    const live = $("toast-live");
    msgEl.textContent = message;
    live.textContent = message;
    popover.classList.toggle("toast-error", isError);
    if (typeof popover.showPopover === "function") {
      try {
        popover.showPopover();
      } catch {
        popover.setAttribute("open", "");
      }
    } else {
      popover.classList.add(":popover-open");
    }
    clearTimeout(state.toastTimer);
    state.toastTimer = setTimeout(() => {
      if (!popover.contains(document.activeElement)) {
        hideToast();
      }
    }, 4000);
  }

  function hideToast() {
    const popover = $("toast-popover");
    if (typeof popover.hidePopover === "function") {
      try {
        popover.hidePopover();
      } catch {
        /* already closed */
      }
    } else {
      popover.classList.remove(":popover-open");
    }
  }

  async function api(url, options = {}) {
    const headers = Object.assign({ "Content-Type": "application/json" }, options.headers || {});
    if (state.token) {
      headers.Authorization = `Bearer ${state.token}`;
    }
    const resp = await fetch(url, Object.assign({}, options, { headers }));
    let data = {};
    try {
      data = await resp.json();
    } catch {
      data = {};
    }
    if (!resp.ok) {
      const err = new Error(data.error || `Request failed (${resp.status})`);
      err.status = resp.status;
      throw err;
    }
    return { data, headers: resp.headers };
  }

  function updateVersionBadge(version) {
    if (!version) return;
    const badge = $("version-badge");
    badge.textContent = `v${version}`;
    badge.className = version.startsWith("2.") ? "badge badge-v2" : "badge badge-neutral";
  }

  async function loadFrontendVersion() {
    try {
      const { data } = await api("/version", { headers: {} });
      updateVersionBadge(data.version);
    } catch {
      /* ignore */
    }
  }

  function switchAuthTab(mode) {
    const isLogin = mode === "login";
    $("tab-login").classList.toggle("active", isLogin);
    $("tab-login").setAttribute("aria-selected", String(isLogin));
    $("tab-register").classList.toggle("active", !isLogin);
    $("tab-register").setAttribute("aria-selected", String(!isLogin));
    $("panel-login").hidden = !isLogin;
    $("panel-register").hidden = isLogin;
    $("auth-error").hidden = true;
    $("auth-error").textContent = "";
  }

  function setupPasswordToggle(btnId, inputId) {
    $(btnId).addEventListener("click", () => {
      const input = $(inputId);
      const btn = $(btnId);
      const show = input.type === "password";
      input.type = show ? "text" : "password";
      btn.setAttribute("aria-pressed", String(show));
      btn.textContent = show ? "Hide" : "Show";
    });
  }

  function setAuthError(msg) {
    const el = $("auth-error");
    el.textContent = msg;
    el.hidden = !msg;
  }

  function setWorkspaceVisible(visible) {
    $("auth-view").hidden = visible;
    $("workspace-view").hidden = !visible;
    $("topbar-user").hidden = !visible;
    if (visible && state.user) {
      $("user-greeting").textContent = state.user.name;
    }
  }

  async function refreshWorkspace() {
    const q = $("filter-query").value.trim();
    const status = $("filter-status").value;
    const priority = $("filter-priority").value;
    const params = new URLSearchParams();
    if (q) params.set("q", q);
    if (status) params.set("status", status);
    if (priority) params.set("priority", priority);
    const qs = params.toString() ? `?${params.toString()}` : "";

    try {
      const [tasksRes, analyticsRes, historyRes] = await Promise.all([
        api(`/api/tasks${qs}`),
        api("/api/analytics/summary"),
        api("/api/analytics/history"),
      ]);
      state.tasks = tasksRes.data.tasks || [];
      if (tasksRes.data.version) {
        updateVersionBadge(tasksRes.data.version);
      }
      renderTasks(state.tasks, tasksRes.data.version || "1.0.0");
      renderMetrics(analyticsRes.data);
      renderHistory(historyRes.data.snapshots || []);
    } catch (err) {
      if (err.status === 401) {
        logout(false);
        setAuthError("Your session expired. Please sign in again.");
      } else {
        showToast(err.message, true);
      }
    }
  }

  function statusLabel(val) {
    if (val === "in_progress") return "In progress";
    if (val === "done") return "Done";
    return "To do";
  }

  function renderMetrics(data) {
    $("metric-total").textContent = String(data.total_tasks ?? 0);
    $("metric-rate").textContent = `${data.completion_rate ?? 0}%`;
    $("metric-workload").textContent = Number(data.workload_index ?? 0).toFixed(1);
    $("metric-pressure").textContent = data.pressure_level || "Idle";
    const podEl = $("pod-indicator");
    if (data.pod_hostname) {
      podEl.textContent = `pod: ${data.pod_hostname}`;
      podEl.hidden = false;
    } else {
      podEl.hidden = true;
    }
  }

  function renderTasks(tasks, version) {
    const showSla = version.startsWith("2.") || tasks.some((t) => typeof t.sla_weight === "number");
    $("th-sla").hidden = !showSla;
    const tbody = $("tasks-tbody");
    tbody.innerHTML = "";
    const empty = $("empty-state");
    const wrapper = $("tasks-table").parentElement;

    if (!tasks.length) {
      wrapper.hidden = true;
      empty.hidden = false;
      return;
    }

    wrapper.hidden = false;
    empty.hidden = true;

    for (const task of tasks) {
      const tr = document.createElement("tr");
      tr.dataset.taskId = String(task.id);

      const titleTh = document.createElement("th");
      titleTh.scope = "row";
      titleTh.className = "task-title-cell";
      titleTh.textContent = task.title;
      if (task.description) {
        const desc = document.createElement("span");
        desc.className = "task-desc";
        desc.textContent = task.description;
        titleTh.appendChild(desc);
      }

      const statusTd = document.createElement("td");
      statusTd.dataset.label = "Status";
      const statusBadge = document.createElement("span");
      statusBadge.className = `badge badge-${task.status}`;
      statusBadge.textContent = statusLabel(task.status);
      statusTd.appendChild(statusBadge);

      const prioTd = document.createElement("td");
      prioTd.dataset.label = "Priority";
      const prioBadge = document.createElement("span");
      prioBadge.className = `badge badge-${task.priority}`;
      prioBadge.textContent = task.priority.charAt(0).toUpperCase() + task.priority.slice(1);
      prioTd.appendChild(prioBadge);

      tr.append(titleTh, statusTd, prioTd);

      if (showSla) {
        const slaTd = document.createElement("td");
        slaTd.dataset.label = "SLA";
        slaTd.textContent = task.sla_weight ? `W${task.sla_weight}` : "—";
        tr.appendChild(slaTd);
      }

      const dueTd = document.createElement("td");
      dueTd.dataset.label = "Due date";
      dueTd.textContent = task.due_date || "—";

      const actionsTd = document.createElement("td");
      actionsTd.className = "col-actions";
      const group = document.createElement("div");
      group.className = "actions-group";

      const nextStatus = task.status === "done" ? "todo" : "done";
      const toggleBtn = document.createElement("button");
      toggleBtn.type = "button";
      toggleBtn.className = "btn btn-secondary btn-sm";
      toggleBtn.textContent = task.status === "done" ? "Reopen" : "Complete";
      toggleBtn.addEventListener("click", () => quickUpdateStatus(task.id, nextStatus));

      const editBtn = document.createElement("button");
      editBtn.type = "button";
      editBtn.className = "btn btn-ghost btn-sm";
      editBtn.textContent = "Edit";
      editBtn.addEventListener("click", () => openTaskDialog(task));

      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "btn btn-ghost btn-sm";
      delBtn.textContent = "Delete";
      delBtn.addEventListener("click", () => openDeleteDialog(task));

      group.append(toggleBtn, editBtn, delBtn);
      actionsTd.appendChild(group);

      tr.append(dueTd, actionsTd);
      tbody.appendChild(tr);
    }
  }

  function renderHistory(snapshots) {
    const tbody = $("history-tbody");
    tbody.innerHTML = "";
    if (!snapshots.length) {
      const tr = document.createElement("tr");
      const td = document.createElement("td");
      td.colSpan = 5;
      td.textContent = "No snapshots recorded yet.";
      tr.appendChild(td);
      tbody.appendChild(tr);
      return;
    }
    for (const s of snapshots) {
      const tr = document.createElement("tr");
      const c1 = document.createElement("td");
      c1.textContent = `#${s.id}`;
      const c2 = document.createElement("td");
      c2.textContent = String(s.total_tasks);
      const c3 = document.createElement("td");
      c3.textContent = `${s.completion_rate}%`;
      const c4 = document.createElement("td");
      c4.textContent = Number(s.workload_index).toFixed(2);
      const c5 = document.createElement("td");
      c5.textContent = s.created_at ? new Date(s.created_at).toLocaleString() : "—";
      tr.append(c1, c2, c3, c4, c5);
      tbody.appendChild(tr);
    }
  }

  async function quickUpdateStatus(taskId, status) {
    try {
      await api(`/api/tasks/${taskId}`, {
        method: "PUT",
        body: JSON.stringify({ status }),
      });
      showToast(status === "done" ? "Task marked complete." : "Task reopened.");
      await refreshWorkspace();
    } catch (err) {
      showToast(err.message, true);
    }
  }

  function openTaskDialog(task = null) {
    const dialog = $("task-dialog");
    $("task-form-error").hidden = true;
    $("task-form-error").textContent = "";
    $("task-id").value = task ? String(task.id) : "";
    $("task-dialog-title").textContent = task ? "Edit task" : "New task";
    $("btn-save-task").textContent = task ? "Save changes" : "Create task";
    $("task-title").value = task ? task.title : "";
    $("task-description").value = task ? task.description || "" : "";
    $("task-status").value = task ? task.status : "todo";
    $("task-priority").value = task ? task.priority : "medium";
    $("task-due").value = task ? task.due_date || "" : "";
    dialog.showModal();
  }

  function openDeleteDialog(task) {
    state.pendingDeleteId = task.id;
    $("delete-dialog-desc").textContent = `Delete "${task.title}"? This action cannot be undone.`;
    $("delete-dialog").showModal();
  }

  function logout(notify = true) {
    state.token = "";
    state.user = null;
    state.tasks = [];
    localStorage.removeItem(TOKEN_KEY);
    $("panel-login").reset();
    $("panel-register").reset();
    switchAuthTab("login");
    setWorkspaceVisible(false);
    if (notify) showToast("Signed out.");
  }

  async function bootstrap() {
    await loadFrontendVersion();

    $("tab-login").addEventListener("click", () => switchAuthTab("login"));
    $("tab-register").addEventListener("click", () => switchAuthTab("register"));
    setupPasswordToggle("toggle-login-pw", "login-password");
    setupPasswordToggle("toggle-reg-pw", "reg-password");

    $("panel-login").addEventListener("submit", async (e) => {
      e.preventDefault();
      setAuthError("");
      const email = $("login-email").value.trim();
      const password = $("login-password").value;
      if (!email || !password) {
        setAuthError("Please enter your email and password.");
        return;
      }
      const btn = $("btn-login-submit");
      btn.disabled = true;
      try {
        const { data } = await api("/api/auth/login", {
          method: "POST",
          body: JSON.stringify({ email, password }),
        });
        state.token = data.token;
        state.user = data.user;
        localStorage.setItem(TOKEN_KEY, state.token);
        setWorkspaceVisible(true);
        await refreshWorkspace();
        showToast(`Welcome back, ${state.user.name}.`);
      } catch (err) {
        setAuthError(err.message);
      } finally {
        btn.disabled = false;
      }
    });

    $("panel-register").addEventListener("submit", async (e) => {
      e.preventDefault();
      setAuthError("");
      const name = $("reg-name").value.trim();
      const email = $("reg-email").value.trim();
      const password = $("reg-password").value;
      if (name.length < 2 || !email || password.length < 6) {
        setAuthError("Provide a valid name, email, and password (6+ characters).");
        return;
      }
      const btn = $("btn-register-submit");
      btn.disabled = true;
      try {
        const { data } = await api("/api/auth/register", {
          method: "POST",
          body: JSON.stringify({ name, email, password }),
        });
        state.token = data.token;
        state.user = data.user;
        localStorage.setItem(TOKEN_KEY, state.token);
        setWorkspaceVisible(true);
        await refreshWorkspace();
        showToast("Account created successfully.");
      } catch (err) {
        setAuthError(err.message);
      } finally {
        btn.disabled = false;
      }
    });

    $("btn-logout").addEventListener("click", () => logout(true));
    $("btn-refresh").addEventListener("click", () => refreshWorkspace());
    $("btn-new-task").addEventListener("click", () => openTaskDialog(null));
    $("btn-empty-create").addEventListener("click", () => openTaskDialog(null));
    $("btn-close-task-dialog").addEventListener("click", () => $("task-dialog").close());
    $("btn-cancel-task").addEventListener("click", () => $("task-dialog").close());

    $("filter-form").addEventListener("submit", (e) => {
      e.preventDefault();
      refreshWorkspace();
    });
    $("btn-clear-filter").addEventListener("click", () => {
      $("filter-query").value = "";
      $("filter-status").value = "";
      $("filter-priority").value = "";
      refreshWorkspace();
    });

    $("task-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const errEl = $("task-form-error");
      errEl.hidden = true;
      const taskId = $("task-id").value;
      const payload = {
        title: $("task-title").value.trim(),
        description: $("task-description").value.trim(),
        status: $("task-status").value,
        priority: $("task-priority").value,
        due_date: $("task-due").value,
      };
      if (payload.title.length < 2) {
        errEl.textContent = "Task title must be at least 2 characters.";
        errEl.hidden = false;
        $("task-title").focus();
        return;
      }
      const btn = $("btn-save-task");
      btn.disabled = true;
      try {
        if (taskId) {
          await api(`/api/tasks/${taskId}`, { method: "PUT", body: JSON.stringify(payload) });
          showToast("Task updated.");
        } else {
          await api("/api/tasks", { method: "POST", body: JSON.stringify(payload) });
          showToast("Task created.");
        }
        $("task-dialog").close();
        await refreshWorkspace();
      } catch (err) {
        errEl.textContent = err.message;
        errEl.hidden = false;
      } finally {
        btn.disabled = false;
      }
    });

    $("delete-dialog").addEventListener("close", async () => {
      const dialog = $("delete-dialog");
      const choice = dialog.returnValue;
      dialog.returnValue = "";
      if (choice === "delete" && state.pendingDeleteId) {
        const id = state.pendingDeleteId;
        state.pendingDeleteId = null;
        try {
          await api(`/api/tasks/${id}`, { method: "DELETE" });
          showToast("Task deleted.");
          await refreshWorkspace();
        } catch (err) {
          showToast(err.message, true);
        }
      } else {
        state.pendingDeleteId = null;
      }
    });

    if (state.token) {
      try {
        const { data } = await api("/api/auth/me");
        state.user = data.user;
        setWorkspaceVisible(true);
        await refreshWorkspace();
      } catch {
        logout(false);
      }
    }
  }

  document.addEventListener("DOMContentLoaded", bootstrap);
})();
