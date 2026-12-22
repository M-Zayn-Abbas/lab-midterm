// Student Task Tracker - frontend logic.
// Every action is a fetch() call to the backend REST API under /api
// (nginx forwards /api/... to the backend container).

const API = "/api";
const state = { status: "all", category: "", q: "" };

const $ = (id) => document.getElementById(id);
const list = $("task-list");
const template = $("task-template");

// ---------------------------------------------------------------- API helper
async function api(path, options = {}) {
  const res = await fetch(API + path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (res.status === 204) return null;
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body.error || `HTTP ${res.status}`);
  return body;
}

// ---------------------------------------------------------------- rendering
function formatDue(task) {
  if (!task.due_date) return "No due date";
  const d = new Date(task.due_date + "T00:00:00");
  const text = d.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
  return task.overdue ? `Overdue · ${text}` : `Due ${text}`;
}

function renderTask(task) {
  const li = template.content.firstElementChild.cloneNode(true);
  li.dataset.id = task.id;
  li.classList.toggle("done", task.done);
  li.classList.toggle("is-overdue", task.overdue);

  li.querySelector(".task-title").textContent = task.title;   // textContent = no HTML injection
  const pr = li.querySelector(".priority");
  pr.textContent = task.priority;
  pr.classList.add(task.priority.toLowerCase());
  li.querySelector(".category").textContent = task.category;
  li.querySelector(".due").textContent = formatDue(task);

  const toggle = li.querySelector(".toggle-btn");
  toggle.textContent = task.done ? "Undo" : "Done";
  toggle.addEventListener("click", () => updateTask(task.id, { done: !task.done }));

  li.querySelector(".delete-btn").addEventListener("click", () => deleteTask(task.id));

  // Inline edit of the title
  const titleEl = li.querySelector(".task-title");
  const input = li.querySelector(".edit-input");
  const editBtn = li.querySelector(".edit-btn");
  const saveBtn = li.querySelector(".save-btn");
  editBtn.addEventListener("click", () => {
    input.value = task.title;
    titleEl.hidden = editBtn.hidden = true;
    input.hidden = saveBtn.hidden = false;
    input.focus();
  });
  const save = () => {
    const title = input.value.trim();
    if (title && title !== task.title) updateTask(task.id, { title });
    else loadAll();
  };
  saveBtn.addEventListener("click", save);
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter") save();
    if (e.key === "Escape") loadAll();
  });
  return li;
}

async function loadTasks() {
  const params = new URLSearchParams({ status: state.status });
  if (state.category) params.set("category", state.category);
  if (state.q) params.set("q", state.q);
  const tasks = await api(`/tasks?${params}`);
  list.replaceChildren(...tasks.map(renderTask));
  $("task-count").textContent = tasks.length
    ? `${tasks.length} task(s) shown`
    : "No tasks match this view.";
}

async function loadStats() {
  const s = await api("/stats");
  $("stat-total").textContent = s.total;
  $("stat-active").textContent = s.active;
  $("stat-done").textContent = s.done;
  $("stat-overdue").textContent = s.overdue;
}

async function loadAll() {
  try {
    await Promise.all([loadTasks(), loadStats()]);
  } catch (err) {
    $("task-count").textContent = `Could not load tasks: ${err.message}`;
  }
}

// ---------------------------------------------------------------- actions
async function updateTask(id, changes) {
  try {
    await api(`/tasks/${id}`, { method: "PUT", body: JSON.stringify(changes) });
  } catch (err) {
    showError(err.message);
  }
  loadAll();
}

async function deleteTask(id) {
  try {
    await api(`/tasks/${id}`, { method: "DELETE" });
  } catch (err) {
    showError(err.message);
  }
  loadAll();
}

function showError(message) {
  $("form-error").textContent = message;
  setTimeout(() => ($("form-error").textContent = ""), 4000);
}

$("task-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const body = {
    title: $("task-title").value,
    priority: $("task-priority").value,
    category: $("task-category").value,
    due_date: $("task-due").value || null,
  };
  try {
    await api("/tasks", { method: "POST", body: JSON.stringify(body) });
    e.target.reset();
    $("task-title").focus();
    loadAll();
  } catch (err) {
    showError(err.message);
  }
});

// ---------------------------------------------------------------- filters
$("status-tabs").addEventListener("click", (e) => {
  const tab = e.target.closest(".tab");
  if (!tab) return;
  document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t === tab));
  state.status = tab.dataset.status;
  loadTasks();
});

$("filter-category").addEventListener("change", (e) => {
  state.category = e.target.value;
  loadTasks();
});

let searchTimer;
$("search-input").addEventListener("input", (e) => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => {          // wait until the user stops typing
    state.q = e.target.value.trim();
    loadTasks();
  }, 300);
});

// ---------------------------------------------------------------- health / info
async function checkHealth() {
  const badge = $("api-status");
  try {
    const h = await api("/health");
    badge.textContent = "API online · DB connected";
    badge.className = "status ok";
    $("server-name").textContent = h.server;
  } catch {
    badge.textContent = "API offline";
    badge.className = "status down";
  }
}

async function loadInfo() {
  try {
    const [info, fe] = await Promise.all([
      api("/info"),
      fetch("/frontend-info").then((r) => r.json()),
    ]);
    $("api-version").textContent = info.version;
    $("frontend-name").textContent = fe.frontend;
  } catch {
    /* footer info is optional */
  }
}

checkHealth();
loadInfo();
loadAll();
setInterval(checkHealth, 15000);
