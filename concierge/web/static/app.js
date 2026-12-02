"use strict";

const STORE_KEY = "dg-concierge-transcript";
let cfg = {};
let guests = [];
let selectedGuest = null;
let transcript = [];
let session = null;
let pending = null;
let busy = false;
let changingGuest = false;
let changingSettings = false;

function saveTranscript() {
  sessionStorage.setItem(STORE_KEY, JSON.stringify(transcript));
}

function pageStatus(message, error = false) {
  const status = $("page-status");
  status.textContent = message;
  status.hidden = !message;
  status.toggleAttribute("data-error", error);
}

async function showSignin() {
  session = null;
  pending = null;
  selectedGuest = null;
  $("workspace").hidden = true;
  $("guest-label").hidden = true;
  $("signout").hidden = true;
  $("signin").hidden = false;
  $("guest-grid").replaceChildren();
  syncAdvanced();
  updateControls();
  pageStatus("Loading guests…");
  guests = await api("/api/guests");
  selectedGuest = guests.find((g) => g.name === "Dhruv Goel" && g.room === "305")?.guest_id
    || guests[0]?.guest_id || null;

  for (const [index, guest] of guests.entries()) {
    const row = document.createElement("button");
    row.style.setProperty("--i", index);
    const initials = guest.name.trim().split(/\s+/).slice(0, 2).map((part) => part[0]).join("");
    row.type = "button";
    row.className = "guest-card";
    row.dataset.guest = guest.guest_id;
    row.innerHTML = `<span class="initials" aria-hidden="true">${escapeHtml(initials)}</span>
      <span><strong>${escapeHtml(guest.name)}</strong><small>Room ${escapeHtml(guest.room)}</small></span>
      ${statusPill(guest.status)}`;
    row.addEventListener("click", () => {
      selectedGuest = guest.guest_id;
      updateControls();
    });
    $("guest-grid").append(row);
  }
  updateControls();
  pageStatus(guests.length ? "" : "No guests are available.");
}

async function changeGuest(signingIn) {
  if (busy || changingGuest || changingSettings || (signingIn && !selectedGuest)) return;
  changingGuest = true;
  updateControls();
  pageStatus(signingIn ? "Signing in…" : "Switching guest…");
  try {
    const me = await api(signingIn ? "/api/signin" : "/api/signout", {
      method: "POST",
      body: signingIn ? { guest_id: selectedGuest } : undefined,
    });
    transcript = [];
    $("input").value = "";
    saveTranscript();
    if (signingIn) showWorkspace(me);
    else await showSignin();
  } catch (err) {
    pageStatus(err.message, true);
  } finally {
    changingGuest = false;
    updateControls();
    if (signingIn && session && !pending) focusComposer();
  }
}

function showWorkspace(me) {
  session = me;
  $("signin").hidden = true;
  $("workspace").hidden = false;
  $("guest-label").hidden = false;
  $("signout").hidden = false;
  $("guest-label").textContent = `${me.guest_name} · Room ${me.room}`;
  pageStatus("");
  $("messages").replaceChildren();
  for (const entry of transcript) {
    if (entry.kind !== "trace") renderEntry(entry);
  }
  if (!transcript.length) {
    push({ kind: "agent", text: `Hi ${me.guest_name.split(" ")[0]}! I can look up your booking and help you check in or check out. What would you like to do?` });
  }
  syncPending(me.pending);
  syncAdvanced();
  scrollMessages();
}

function syncPending(next) {
  pending = next || null;
  let found = false;
  for (const entry of transcript) {
    if (entry.kind !== "card") continue;
    if (entry.pending.approval_id === pending?.approval_id) {
      entry.verdict = null;
      found = true;
    } else if (!entry.verdict) {
      entry.verdict = "closed";
    }
    const card = $(entry.pending.approval_id);
    if (card) card.replaceWith(buildCard(entry));
  }
  if (pending && !found) push({ kind: "card", pending, verdict: null });
  saveTranscript();
  updateControls();
}

function push(entry) {
  transcript.push(entry);
  saveTranscript();
  if (entry.kind !== "trace" || $("trace")) renderEntry(entry);
  // Animate only what was just added; rebuilding the transcript on reload stays still.
  if (entry.kind !== "trace") $("messages").lastElementChild?.classList.add("enter");
}

function scrollMessages() {
  const box = $("messages");
  box.scrollTop = box.scrollHeight;
}

function agentLine(bubble) {
  const line = document.createElement("div");
  line.className = "agent-line";
  line.innerHTML = `<span class="bell-avatar">${bellIcon()}</span>`;
  line.append(bubble);
  return line;
}

// Only fixed markup is emitted. Every text fragment passes through the escaper.
function inlineMarkdown(text, depth = 0) {
  if (depth >= 8) return escapeHtml(text);
  const pattern = /`([^`\n]+)`|\*\*\*([^*\n]+)\*\*\*|___([^_\n]+)___|\*\*(.+?)\*\*|__(.+?)__|\*([^*\n]+)\*|_([^_\n]+)_/g;
  let html = "";
  let start = 0;
  for (const match of text.matchAll(pattern)) {
    html += escapeHtml(text.slice(start, match.index));
    const [, code, bothStars, bothUnderscores, boldStars, boldUnderscores, italicsStars, italicsUnderscores] = match;
    if (code !== undefined) html += `<code>${escapeHtml(code)}</code>`;
    else if (bothStars || bothUnderscores) html += `<strong><em>${escapeHtml(bothStars || bothUnderscores)}</em></strong>`;
    else if (boldStars || boldUnderscores) html += `<strong>${inlineMarkdown(boldStars || boldUnderscores, depth + 1)}</strong>`;
    else html += `<em>${escapeHtml(italicsStars || italicsUnderscores)}</em>`;
    start = match.index + match[0].length;
  }
  return html + escapeHtml(text.slice(start));
}

function markdown(text) {
  let html = "";
  let block = "";
  for (const line of String(text ?? "").split(/\r\n?|\n/)) {
    const item = line.match(/^\s*(?:[-*+]|\d+[.)])\s+(.+)$/);
    const type = !line.trim() ? "" : item ? (/^\s*\d/.test(line) ? "ol" : "ul") : "p";
    if (type !== block) {
      if (block) html += `</${block}>`;
      if (type) html += `<${type}>`;
    } else if (type === "p") html += "<br>";
    if (item) html += `<li>${inlineMarkdown(item[1])}</li>`;
    else if (type) html += inlineMarkdown(line);
    block = type;
  }
  return html + (block ? `</${block}>` : "");
}

function renderEntry(entry) {
  if (entry.kind === "trace") {
    renderTrace(entry);
    return;
  }
  const box = $("messages");
  if (entry.kind === "card") {
    box.append(buildCard(entry));
  } else if (entry.kind === "booking") {
    box.append(buildBooking(entry.booking));
  } else {
    const bubble = document.createElement("div");
    bubble.className = `msg ${entry.kind}`;
    if (entry.kind === "agent" || entry.kind === "stop") {
      bubble.innerHTML = markdown(entry.text);
      box.append(agentLine(bubble));
    } else {
      bubble.textContent = entry.text;
      box.append(bubble);
    }
  }
  scrollMessages();
}

function cardList(items) {
  return `<ul class="card-list">${items.map((item) => `<li>${escapeHtml(item)}</li>`).join("")}</ul>`;
}

function buildBooking(booking) {
  const calendar = '<svg class="calendar" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true"><rect x="3" y="5" width="18" height="16" rx="3"/><path d="M7 3v4m10-4v4M3 10h18"/></svg>';
  const dates = [
    ["Check-in", booking.check_in_display],
    ["Checkout", booking.checkout_display],
    ["Scheduled arrival", booking.scheduled_check_in_display],
    ["Scheduled checkout", booking.scheduled_checkout_display],
  ].filter(([, value]) => value);
  const checklist = booking.upcoming_checklist;
  const card = document.createElement("article");
  card.className = "booking-card";
  card.innerHTML = `
    <div class="booking-title"><h3>Room ${escapeHtml(booking.room)}</h3>${statusPill(booking.status)}</div>
    <div class="booking-dates">${dates.map(([label, value]) => `
      <div>${calendar}<span><strong>${label}</strong><br>${escapeHtml(value)}</span></div>`).join("")}</div>
    <p><strong>Balance due</strong> ${escapeHtml(booking.balance_due)}</p>
    ${checklist?.items?.length ? `<p><strong>${checklist.for === "checkout" ? "Checkout checklist" : "Arrival checklist"}</strong></p>${cardList(checklist.items)}` : ""}`;
  return card;
}

function buildCard(entry) {
  const p = entry.pending;
  const pv = p.preview || {};
  const isCheckout = p.tool === "request_checkout";
  const card = document.createElement("article");
  card.id = p.approval_id;
  card.className = "action-card";
  const items = pv.guest_checklist || [];
  card.innerHTML = `
    <h3>${isCheckout ? "Confirm checkout" : "Confirm check-in"}</h3>
    <p class="hint">Reference ${escapeHtml(p.approval_id)}</p>
    <dl>
      <dt>Guest</dt><dd>${escapeHtml(pv.guest_name)}</dd>
      <dt>Room</dt><dd>${escapeHtml(pv.room)}</dd>
      <dt>When</dt><dd>${escapeHtml(pv.when_display)}</dd>
      <dt>What happens</dt><dd>${escapeHtml(pv.effect)}</dd>
    </dl>
    ${items.length ? `<p>${isCheckout ? "Before you leave" : "When you arrive"}</p>${cardList(items)}` : ""}
    <div class="buttons"></div>`;
  const buttons = card.querySelector(".buttons");
  if (entry.verdict) {
    const verdict = document.createElement("span");
    verdict.className = `verdict ${entry.verdict}`;
    verdict.textContent = { approved: "Approved", rejected: "Rejected", closed: "No longer pending" }[entry.verdict];
    buttons.append(verdict);
  } else {
    for (const approved of [true, false]) {
      const button = document.createElement("button");
      button.className = approved ? "btn" : "btn danger";
      button.type = "button";
      button.textContent = approved ? "Approve" : "Reject";
      button.addEventListener("click", () => runTurn("/api/decision", {
        approval_id: p.approval_id, approved,
      }, entry));
      buttons.append(button);
    }
  }
  return card;
}

function updateControls() {
  const locked = busy || changingGuest || changingSettings;
  const guest = guests.find((item) => item.guest_id === selectedGuest);
  $("continue").disabled = !guest || changingGuest;
  $("continue").textContent = guest ? `Continue as ${guest.name}` : "Continue";
  for (const row of $("guest-grid").children) {
    row.setAttribute("aria-pressed", row.dataset.guest === selectedGuest);
    row.disabled = changingGuest;
  }
  $("signout").disabled = locked;
  $("input").disabled = locked || !!pending;
  $("send").disabled = $("input").disabled || !$("input").value.trim();
  $("input").placeholder = busy ? "Concierge is replying…" : pending ? "Respond to the approval above" : "Ask about your stay";
  document.querySelectorAll(".action-card button").forEach((button) => { button.disabled = locked; });
  for (const id of ["demo-limit", "reset"]) {
    if ($(id)) $(id).disabled = locked;
  }
}

function focusComposer() {
  if (matchMedia("(pointer: fine)").matches) $("input").focus();
}

async function runTurn(path, body, decision) {
  if (busy || changingGuest || changingSettings) return;
  if (decision ? decision.verdict || decision.pending.approval_id !== pending?.approval_id : pending) return;
  busy = true;
  if (!decision) {
    $("input").value = "";
    push({ kind: "guest", text: body.message });
  }
  updateControls();

  const bubble = document.createElement("div");
  bubble.className = "msg agent working";
  bubble.setAttribute("aria-label", "Concierge is replying");
  bubble.innerHTML = '<span class="dots" aria-hidden="true"><i></i><i></i><i></i></span><span aria-hidden="true"></span>';
  const working = agentLine(bubble);
  working.classList.add("enter");
  $("messages").append(working);
  const started = performance.now();
  const tick = () => {
    if (cfg.show_timings) bubble.lastElementChild.textContent = `${((performance.now() - started) / 1000).toFixed(1)} s`;
  };
  tick();
  scrollMessages();
  const timer = setInterval(tick, 100);

  try {
    const result = await api(path, { method: "POST", body });
    if (decision) decision.verdict = body.approved ? "approved" : "rejected";
    const events = result.trace || [];
    push({ kind: "trace", request_id: result.request_id, events });
    const lookup = events.findLast((event) => event.type === "tool_result"
      && event.tool === "get_my_booking" && event.ok && event.result?.booking);
    working.remove();
    if (result.reply) push({ kind: result.stopped ? "stop" : "agent", text: result.reply });
    if (lookup) push({ kind: "booking", booking: lookup.result.booking });
    syncPending(result.pending);
    if (decision) $(decision.pending.approval_id)?.classList.add("resolved");
  } catch (err) {
    working.remove();
    await recoverTurn(err);
  } finally {
    clearInterval(timer);
    working.remove();
    busy = false;
    updateControls();
    if (session && !pending && !$("advanced-sheet")?.open) focusComposer();
  }
}

async function recoverTurn(err) {
  try {
    if (err.status === 401) throw err;
    session = await api("/api/me");
    syncPending(session.pending);
  } catch (sessionError) {
    if (sessionError.status === 401) {
      transcript = [];
      saveTranscript();
      try { await showSignin(); } catch (loadError) { pageStatus(loadError.message, true); }
      return;
    }
  }
  push({ kind: "error", text: err.message });
}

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
      return [`approval_gate: ${escapeHtml(ev.status)}`, "", ev.status === "approved" ? "ok" : "bad"];
    case "approval_pending": return ["approval_gate: PAUSED (interrupt) for guest approval", `${escapeHtml(ev.tool)} ${code(ev.args)}`, "wait"];
    case "tool_result": {
      const detail = ev.ok ? "ok" : `${escapeHtml(ev.error_code || "error")}: ${escapeHtml(ev.result?.message || "")}`;
      return [`tools: MCP ${escapeHtml(ev.tool)}`, detail, ev.ok ? "ok" : "bad"];
    }
    case "steps_used": return ["tools: tool steps used", String(ev.tool_steps), ""];
    default: return [escapeHtml(ev.type), "", ""];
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
    li.innerHTML = `${cfg.show_timings ? `<span class="ms">${escapeHtml(ev.ms)} ms</span>` : ""}<span class="kind">${kind}</span>${detail ? `<div>${detail}</div>` : ""}`;
    list.appendChild(li);
  }
  updateTraceCount();
}

function updateTraceCount() {
  const count = transcript.filter((entry) => entry.kind === "trace").length;
  $("trace-count").textContent = count ? ` (${count} request${count === 1 ? "" : "s"})` : "";
}

function syncAdvanced() {
  if (!session || !advancedEnabled()) {
    $("advanced-button")?.remove();
    $("advanced-sheet")?.remove();
    return;
  }
  if ($("advanced-sheet")) return;

  const button = document.createElement("button");
  button.type = "button";
  button.id = "advanced-button";
  button.className = "icon-btn";
  button.textContent = "Advanced";
  button.setAttribute("aria-haspopup", "dialog");
  $("header-actions").append(button);
  const sheet = document.createElement("dialog");
  sheet.className = "sheet";
  sheet.id = "advanced-sheet";
  sheet.setAttribute("aria-labelledby", "advanced-title");
  sheet.innerHTML = `
    <div class="sheet-header"><h2 id="advanced-title">Advanced</h2><form method="dialog"><button class="icon-btn" autofocus>Close</button></form></div>
    <label class="setting" ${cfg.demo_step_limit_switch ? "" : "hidden"}>
      <span>Demo: step limit = ${escapeHtml(cfg.demo_step_limit_value)}<small>Normal limit: ${escapeHtml(cfg.max_tool_steps)}.</small></span>
      <input type="checkbox" id="demo-limit" role="switch">
    </label>
    <div class="setting"><span>Reset demo data<small>Restore all bookings to their starting values.</small></span>
      <button id="reset" class="icon-btn" type="button">Reset</button></div>
    <p class="toast" id="settings-toast" role="status"></p>
    <details class="panel" id="trace-panel">
      <summary>Agent trace<span id="trace-count" class="hint"></span></summary>
      <p class="hint">Guest requests, decisions, tool results and step limits for this session.</p>
      <ol id="trace" class="trace"></ol>
    </details>`;
  document.body.append(sheet);
  button.addEventListener("click", () => sheet.showModal());
  $("demo-limit").checked = !!session.demo_step_limit;
  $("demo-limit").addEventListener("change", (event) => changeSetting(event.target.checked));
  $("reset").addEventListener("click", () => {
    if (window.confirm("Reset all demo bookings to their starting values?")) changeSetting();
  });

  const panel = $("trace-panel");
  const key = "dg-panel-trace-panel";
  panel.open = localStorage.getItem(key) === "1";
  panel.addEventListener("toggle", () => localStorage.setItem(key, panel.open ? "1" : "0"));
  for (const entry of transcript) {
    if (entry.kind === "trace") renderTrace(entry);
  }
  updateTraceCount();
  updateControls();
}

async function changeSetting(stepLimit) {
  if (busy || changingGuest || changingSettings) return;
  changingSettings = true;
  updateControls();
  const toast = $("settings-toast");
  toast.removeAttribute("data-error");
  toast.textContent = stepLimit === undefined ? "Resetting demo data…" : "Updating tool-step limit…";
  try {
    if (stepLimit === undefined) {
      const result = await api("/api/reset-demo-data", { method: "POST" });
      toast.textContent = result.message;
    } else {
      const result = await api("/api/settings", { method: "POST", body: { demo_step_limit: stepLimit } });
      session.demo_step_limit = result.demo_step_limit;
      toast.textContent = `Tool-step limit for this session is now ${result.step_limit}.`;
    }
  } catch (err) {
    toast.setAttribute("data-error", "");
    toast.textContent = err.message;
  } finally {
    changingSettings = false;
    if ($("demo-limit")) $("demo-limit").checked = !!session.demo_step_limit;
    updateControls();
  }
}

async function boot() {
  $("continue").addEventListener("click", () => changeGuest(true));
  $("signout").addEventListener("click", () => changeGuest(false));
  $("input").addEventListener("input", updateControls);
  $("composer").addEventListener("submit", (event) => {
    event.preventDefault();
    const message = $("input").value.trim();
    if (message) runTurn("/api/chat", { message });
  });
  window.addEventListener("storage", (event) => {
    if (event.key === ADVANCED_KEY || event.key === null) syncAdvanced();
  });
  window.addEventListener("pageshow", syncAdvanced);

  updateControls();
  pageStatus("Loading concierge…");
  cfg = await api("/api/config");
  $("app-title").textContent = cfg.title;
  $("app-tagline").textContent = cfg.tagline;
  $("footer").textContent = cfg.footer;
  try {
    const saved = JSON.parse(sessionStorage.getItem(STORE_KEY) || "[]");
    if (Array.isArray(saved)) transcript = saved;
  } catch { /* Start with an empty transcript. */ }
  try {
    showWorkspace(await api("/api/me"));
  } catch (err) {
    if (err.status !== 401) throw err;
    transcript = [];
    saveTranscript();
    await showSignin();
  }
}

boot().catch((err) => pageStatus(err.message, true));
