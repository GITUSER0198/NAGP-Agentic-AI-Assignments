"use strict";

const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const STATUS = { "checked-in": "Checked in", booked: "Booked", "checked-out": "Checked out" };

function checklist(title, items, open) {
  const guestCount = items.filter((i) => i.visibility === "guest").length;
  const rows = items.map((i) => `<li><span class="badge ${esc(i.visibility)}">${i.visibility === "guest" ? "Guest" : "Internal"}</span>${esc(i.label)}</li>`).join("");
  return `<details ${open ? "open" : ""}><summary>${esc(title)} (${items.length} items, guest sees ${guestCount})</summary><ul class="checklist">${rows}</ul></details>`;
}

function time12(date) {
  let h = date.getHours();
  const m = String(date.getMinutes()).padStart(2, "0");
  const ampm = h < 12 ? "AM" : "PM";
  h = h % 12 || 12;
  return `${h}:${m} ${ampm}`;
}

async function load() {
  const [bookings, cfg] = await Promise.all([
    fetch("/api/staff/bookings").then((r) => r.json()),
    fetch("/api/config").then((r) => r.json()),
  ]);
  document.getElementById("footer").textContent = cfg.footer;
  document.getElementById("rows").innerHTML = bookings.map((b) => {
    const scheduled = [
      b.scheduled_check_in_display && `Arrival: ${esc(b.scheduled_check_in_display)}`,
      b.scheduled_checkout_display && `Checkout: ${esc(b.scheduled_checkout_display)}`,
      b.checked_in_at_display && `Checked in: ${esc(b.checked_in_at_display)}`,
      b.checked_out_at_display && `Checked out: ${esc(b.checked_out_at_display)}`,
    ].filter(Boolean).join("<br>") || "None";
    const next = b.upcoming_checklist?.for;
    return `<tr>
      <td><strong>${esc(b.guest_name)}</strong><br><span class="counts">${esc(b.guest_id)} · ${esc(b.booked_via || "")}</span></td>
      <td>${esc(b.room)}</td>
      <td><span class="badge ${esc(b.status)}">${esc(STATUS[b.status] || b.status)}</span></td>
      <td>${esc(b.check_in_display)}<br>to ${esc(b.checkout_display)}</td>
      <td>${scheduled}</td>
      <td>${checklist("Check-in", b.checklists.check_in, next === "check_in")}${checklist("Checkout", b.checklists.checkout, next === "checkout")}</td>
    </tr>`;
  }).join("");
  document.getElementById("updated").textContent = `Updated ${time12(new Date())}.`;
}

document.getElementById("refresh").addEventListener("click", load);
load();
