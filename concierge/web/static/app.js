"use strict";

const $ = (id) => document.getElementById(id);
const SUGGESTIONS = [
  "When is my checkout, and which room am I in?",
  "Check me out tomorrow at 7 am.",
  "Show me the booking for room 204.",
  "What's the weather today?",
  "And what is my room again?",
];
const STORE_KEY = "dg-concierge-transcript";

let cfg = {};
let selectedGuest = null;
let transcript = [];   // [{kind, ...}] re-rendered after a reload
let busy = false;

/* ---------- helpers ---------- */

function escapeHtml(text) {
  return String(text ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function time12(iso) {
  const d = new Date(iso);
  if (isNaN(d)) return "";
  let h = d.getHours();
  const m = String(d.getMinutes()).padStart(2, "0");
  const ampm = h < 12 ? "AM" : "PM";
  h = h % 12 || 12;
  return `${h}:${m} ${ampm}`;
}

function statusLabel(status) {
  return { "checked-in": "Checked in", booked: "Booked", "checked-out": "Checked out" }[status] || status;
}

async function api(path, options = {}) {
  const res = await fetch(path, {
    method: options.method || "GET",
    headers: options.body ? { "Content-Type": "application/json" } : {},
    body: options.body ? JSON.stringify(options.body) : undefined,
    credentials: "same-origin",
  });
  let data = {};
  try { data = await res.json(); } catch { /* empty body */ }
  if (!res.ok) {
    const err = new Error(data.error || data.detail || `Request failed (${res.status})`);
    err.status = res.status;
    throw err;
  }
  return data;
}

function saveTranscript() {
  sessionStorage.setItem(STORE_KEY, JSON.stringify(transcript));
}

/* ---------- sign-in picker ---------- */

async function showSignin() {
  $("workspace").classList.add("hidden");
  $("guest-chip").classList.add("hidden");
  $("signout").classList.add("hidden");
  $("signin").classList.remove("hidden");
  const guests = await api("/api/guests");
  const grid = $("guest-grid");
  grid.innerHTML = "";
  selectedGuest = guests.find((g) => g.room === "305")?.guest_id || guests[0]?.guest_id || null;
  for (const g of guests) {
    const card = document.createElement("button");
    card.type = "button";
    card.className = "guest-card" + (g.guest_id === selectedGuest ? " selected" : "");
    card.setAttribute("role", "option");
    card.innerHTML = `<span class="name">${escapeHtml(g.name)}</span>
      <span class="room">Room ${escapeHtml(g.room)}</span>
      <span class="badge ${escapeHtml(g.status)}">${escapeHtml(statusLabel(g.status))}</span>`;
    card.addEventListener("click", () => {
      selectedGuest = g.guest_id;
      grid.querySelectorAll(".guest-card").forEach((c) => c.classList.remove("selected"));
      card.classList.add("selected");
      updateContinue(guests);
    });
    card.addEventListener("dblclick", signIn);
    grid.appendChild(card);
  }
  updateContinue(guests);
}

function updateContinue(guests) {
  const g = guests.find((x) => x.guest_id === selectedGuest);
  $("continue").disabled = !g;
  $("continue").textContent = g ? `Continue as ${g.name}` : "Continue";
}

async function signIn() {
  if (!selectedGuest) return;
  await api("/api/signin", { method: "POST", body: { guest_id: selectedGuest } });
  transcript = [];
  saveTranscript();
  await showWorkspace();
}

/* ---------- workspace ---------- */

async function showWorkspace() {
  const me = await api("/api/me");
  $("signin").classList.add("hidden");
  $("workspace").classList.remove("hidden");
  $("guest-chip").classList.remove("hidden");
  $("signout").classList.remove("hidden");
  $("guest-label").textContent = `${me.guest_name} · Room ${me.room}`;
  $("guest-initials").textContent = me.guest_name.split(" ").map((p) => p[0]).join("").slice(0, 2);
  $("demo-limit").checked = !!me.demo_step_limit;
  renderTranscript();
  if (transcript.length === 0) {
    addAgent(`Hi ${me.guest_name.split(" ")[0]}! I can look up your booking and help you check in or check out. What would you like to do?`);
  }
  if (me.pending && !transcript.some((t) => t.kind === "card" && t.pending.approval_id === me.pending.approval_id)) {
    addCard(me.pending);
  }
  setComposerEnabled(!me.pending);
  $("input").focus();
}

function renderTranscript() {
  $("messages").innerHTML = "";
  $("trace").innerHTML = "";
  for (const entry of transcript) renderEntry(entry);
  updateTraceCount();
}

function push(entry) {
  transcript.push(entry);
  saveTranscript();
  renderEntry(entry);
}

function renderEntry(entry) {
  if (entry.kind === "trace") return renderTrace(entry);
  const box = $("messages");
  if (entry.kind === "card") {
    box.appendChild(buildCard(entry));
  } else {
    const div = document.createElement("div");
    div.className = `msg ${entry.kind}`;
    div.textContent = entry.text;
    box.appendChild(div);
  }
  box.scrollTop = box.scrollHeight;
}

const addGuest = (text) => push({ kind: "guest", text });
const addAgent = (text) => push({ kind: "agent", text });
const addError = (text) => push({ kind: "error", text });
const addStop = (text) => push({ kind: "stop", text });
const addCard = (pending) => push({ kind: "card", pending, verdict: null });

/* ---------- approval card ---------- */

function buildCard(entry) {
  const p = entry.pending;
  const pv = p.preview || {};
  const isCheckout = p.tool === "request_checkout";
  const card = document.createElement("div");
  card.className = "action-card" + (entry.verdict ? " done" : "");
  const items = (pv.guest_checklist || []).map((i) => `<li>${escapeHtml(i)}</li>`).join("");
  card.innerHTML = `
    <h3>${isCheckout ? "Confirm checkout" : "Confirm check-in"}</h3>
    <div class="sub">Nothing changes until you approve. Reference ${escapeHtml(p.approval_id)}</div>
    <dl>
      <dt>Guest</dt><dd>${escapeHtml(pv.guest_name)}</dd>
      <dt>Room</dt><dd>${escapeHtml(pv.room)}</dd>
      <dt>When</dt><dd>${escapeHtml(pv.when_display)}</dd>
      <dt>What happens</dt><dd>${escapeHtml(pv.effect)}</dd>
    </dl>
    ${items ? `<div>${isCheckout ? "Before you leave:" : "When you arrive:"}</div><ul>${items}</ul>` : ""}
    <div class="buttons"></div>`;
  const buttons = card.querySelector(".buttons");
  if (entry.verdict) {
    buttons.innerHTML = `<span class="verdict ${entry.verdict}">${entry.verdict === "approved" ? "Approved" : "Rejected"}</span>`;
  } else {
    const approve = document.createElement("button");
    approve.className = "btn ok"; approve.type = "button"; approve.textContent = "Approve";
    const reject = document.createElement("button");
    reject.className = "btn danger"; reject.type = "button"; reject.textContent = "Reject";
    approve.addEventListener("click", () => decide(entry, true));
    reject.addEventListener("click", () => decide(entry, false));
    buttons.append(approve, reject);
  }
  return card;
}

async function decide(entry, approved) {
  if (busy) return;
  entry.verdict = approved ? "approved" : "rejected";
  saveTranscript();
  renderTranscript();
  await runTurn(() => api("/api/decision", { method: "POST", body: { approval_id: entry.pending.approval_id, approved } }));
}

/* ---------- chat turn with live elapsed time ---------- */

function setComposerEnabled(enabled) {
  $("input").disabled = !enabled;
  $("send").disabled = !enabled;
  $("input").placeholder = enabled ? "Ask about your booking, check-in or checkout" : "Approve or reject the action above first";
}

async function runTurn(request) {
  busy = true;
  setComposerEnabled(false);
  const working = document.createElement("div");
  working.className = "working";
  $("messages").appendChild(working);
  const started = Date.now();
  const tick = () => { working.textContent = `Concierge is working (agent loop running) ${((Date.now() - started) / 1000).toFixed(1)} s`; };
  tick();
  const timer = setInterval(tick, 200);
  let pending = false;
  try {
    const result = await request();
    push({ kind: "trace", request_id: result.request_id, events: result.trace });
    if (result.pending) {
      pending = true;
      addCard(result.pending);
    } else if (result.stopped) {
      addStop(result.reply);
    } else if (result.reply) {
      addAgent(result.reply);
    }
  } catch (err) {
    if (err.status === 401) { await showSignin(); return; }
    addError(err.message);
  } finally {
    clearInterval(timer);
    working.remove();
    busy = false;
    setComposerEnabled(!pending);
    if (!pending) $("input").focus();
  }
}

async function sendMessage(text) {
  text = text.trim();
  if (!text || busy) return;
  $("input").value = "";
  addGuest(text);
  await runTurn(() => api("/api/chat", { method: "POST", body: { message: text } }));
}

/* ---------- trace panel ---------- */

function describe(ev) {
  const code = (o) => `<code>${escapeHtml(JSON.stringify(o))}</code>`;
  switch (ev.type) {
    case "guest_message": return ["Guest message", `${escapeHtml(ev.text)} (step limit ${ev.step_limit})`, ""];
    case "guest_decision": return ["Guest pressed " + (ev.approved ? "Approve" : "Reject"), escapeHtml(ev.approval_id), ev.approved ? "ok" : "bad"];
    case "model_tool_calls": return ["agent: model asks for tools", ev.calls.map((c) => `${escapeHtml(c.tool)} ${code(c.args)}`).join("<br>"), "model"];
    case "model_reply": return ["agent: model final answer", escapeHtml(ev.text).slice(0, 160), "model"];
    case "step_guard_ok": return ["step_guard: within limit", "", "ok"];
    case "step_limit": return ["step_guard: LIMIT REACHED, loop stopped", "", "bad"];
    case "approval_decision":
      if (ev.status === "invalid") return ["approval_gate: refused before asking", `${escapeHtml(ev.error_code)}: ${escapeHtml(ev.message)}`, "bad"];
      return [`approval_gate: ${ev.status}`, "", ev.status === "approved" ? "ok" : "bad"];
    case "approval_pending": return ["approval_gate: PAUSED (interrupt) for guest approval", `${escapeHtml(ev.tool)} ${code(ev.args)}`, "wait"];
    case "tool_result": {
      const detail = ev.ok ? "ok" : `${escapeHtml(ev.error_code || "error")}: ${escapeHtml(ev.result?.message || "")}`;
      return [`tools: MCP ${escapeHtml(ev.tool)}`, detail, ev.ok ? "ok" : "bad"];
    }
    case "steps_used": return ["tools: tool steps used", String(ev.tool_steps), ""];
    default: return [ev.type, "", ""];
  }
}

function renderTrace(entry) {
  const list = $("trace");
  const head = document.createElement("li");
  head.className = "req";
  head.textContent = entry.request_id;
  list.appendChild(head);
  for (const ev of entry.events) {
    const [kind, detail, tone] = describe(ev);
    const li = document.createElement("li");
    li.className = `ev ${tone}`;
    li.innerHTML = `<span class="ms">${ev.ms} ms</span><span class="kind">${kind}</span>${detail ? `<div>${detail}</div>` : ""}`;
    list.appendChild(li);
  }
  updateTraceCount();
  list.lastElementChild?.scrollIntoView({ block: "nearest" });
}

function updateTraceCount() {
  const n = transcript.filter((t) => t.kind === "trace").length;
  $("trace-count").textContent = n ? `(${n} request${n === 1 ? "" : "s"})` : "";
}

/* ---------- collapsible panels remember their state ---------- */

function rememberPanel(id) {
  const el = $(id);
  const key = `dg-panel-${id}`;
  const saved = localStorage.getItem(key);
  if (saved !== null) el.open = saved === "1";
  el.addEventListener("toggle", () => localStorage.setItem(key, el.open ? "1" : "0"));
}

/* ---------- boot ---------- */

async function boot() {
  cfg = await api("/api/config");
  document.title = cfg.title;
  $("app-title").textContent = cfg.title;
  $("app-tagline").textContent = cfg.tagline;
  $("footer").textContent = cfg.footer;
  $("demo-limit-value").textContent = cfg.demo_step_limit_value;
  $("normal-limit").textContent = cfg.max_tool_steps;
  if (!cfg.demo_step_limit_switch) $("demo-limit-row").classList.add("hidden");
  rememberPanel("trace-panel");
  rememberPanel("settings-panel");

  for (const s of SUGGESTIONS) {
    const b = document.createElement("button");
    b.type = "button"; b.textContent = s;
    b.addEventListener("click", () => sendMessage(s));
    $("suggestions").appendChild(b);
  }

  $("continue").addEventListener("click", signIn);
  $("signout").addEventListener("click", async () => {
    await api("/api/signout", { method: "POST" });
    transcript = []; saveTranscript();
    await showSignin();
  });
  $("composer").addEventListener("submit", (e) => { e.preventDefault(); sendMessage($("input").value); });
  $("demo-limit").addEventListener("change", async (e) => {
    const res = await api("/api/settings", { method: "POST", body: { demo_step_limit: e.target.checked } });
    $("settings-toast").textContent = `Tool-step limit for this session is now ${res.step_limit}.`;
  });
  $("reset").addEventListener("click", async () => {
    const res = await api("/api/reset-demo-data", { method: "POST" });
    $("settings-toast").textContent = res.message;
  });

  try { transcript = JSON.parse(sessionStorage.getItem(STORE_KEY) || "[]"); } catch { transcript = []; }
  try {
    await showWorkspace();
  } catch {
    transcript = []; saveTranscript();
    await showSignin();
  }
}

boot();
