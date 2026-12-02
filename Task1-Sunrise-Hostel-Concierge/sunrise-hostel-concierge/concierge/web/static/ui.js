"use strict";

const $ = (id) => document.getElementById(id);
const ADVANCED_KEY = "dg-advanced";
const advancedEnabled = () => localStorage.getItem(ADVANCED_KEY) === "1";
const THEME_KEY = "dg-concierge-theme";
const systemTheme = matchMedia("(prefers-color-scheme: dark)");

function bellIcon(navy = "var(--navy)", amber = "var(--accent)") {
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 40" aria-hidden="true">
    <rect width="40" height="40" rx="12" fill="${navy}"/>
    <path d="M11 25a9 9 0 0 1 18 0Z" fill="${amber}"/>
    <circle cx="20" cy="14" r="2" fill="${amber}"/>
    <path d="M9 29h22" stroke="${amber}" stroke-width="2.5" stroke-linecap="round"/>
  </svg>`;
}

function escapeHtml(text) {
  return String(text ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function statusPill(status) {
  const label = { "checked-in": "Checked in", booked: "Booked", "checked-out": "Checked out" }[status] || status;
  return `<span class="badge ${escapeHtml(status)}">${escapeHtml(label)}</span>`;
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

function updateTheme() {
  const saved = localStorage.getItem(THEME_KEY);
  const dark = saved === "dark" || (saved !== "light" && systemTheme.matches);
  document.documentElement.dataset.theme = dark ? "dark" : "light";
  const button = document.querySelector("[data-theme-toggle]");
  const label = dark ? "Switch to light theme" : "Switch to dark theme";
  button.setAttribute("aria-label", label);
  button.title = label;
  button.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" aria-hidden="true">
    ${dark ? '<circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5"/>' : '<path d="M20.7 15A9 9 0 0 1 9 3.3 9 9 0 1 0 20.7 15Z"/>'}
  </svg>`;
}

document.querySelector("[data-theme-toggle]").addEventListener("click", () => {
  localStorage.setItem(THEME_KEY, document.documentElement.dataset.theme === "dark" ? "light" : "dark");
  updateTheme();
});
systemTheme.addEventListener("change", updateTheme);
window.addEventListener("storage", (event) => {
  if (event.key === THEME_KEY || event.key === null) updateTheme();
});
updateTheme();

document.querySelectorAll("[data-bell]").forEach((mark) => { mark.innerHTML = bellIcon(); });
const colors = getComputedStyle(document.documentElement);
const favicon = document.createElement("link");
favicon.rel = "icon";
favicon.href = "data:image/svg+xml," + encodeURIComponent(bellIcon(
  colors.getPropertyValue("--navy").trim(), colors.getPropertyValue("--accent").trim(),
));
document.head.append(favicon);
