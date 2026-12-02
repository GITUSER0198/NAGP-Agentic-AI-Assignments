"use strict";

function checklist(title, items, open, key) {
  const guestCount = items.filter((item) => item.visibility === "guest").length;
  const rows = items.map((item) => `<li><span class="badge ${escapeHtml(item.visibility)}">${item.visibility === "guest" ? "Guest" : "Internal"}</span>${escapeHtml(item.label)}</li>`).join("");
  return `<details data-key="${escapeHtml(key)}" ${open ? "open" : ""}><summary>${title} (${items.length} items, guest sees ${guestCount})</summary><ul>${rows}</ul></details>`;
}

function renderBooking(booking) {
  const scheduled = [
    booking.scheduled_check_in_display && `Arrival: ${escapeHtml(booking.scheduled_check_in_display)}`,
    booking.scheduled_checkout_display && `Checkout: ${escapeHtml(booking.scheduled_checkout_display)}`,
    booking.checked_in_at_display && `Checked in: ${escapeHtml(booking.checked_in_at_display)}`,
    booking.checked_out_at_display && `Checked out: ${escapeHtml(booking.checked_out_at_display)}`,
  ].filter(Boolean).join("<br>") || "None";
  const next = booking.upcoming_checklist?.for;
  const sections = [["Check-in", "check_in"], ["Checkout", "checkout"]].map(([title, kind]) => {
    const key = `dg-staff-${booking.guest_id}-${kind}`;
    const saved = localStorage.getItem(key);
    return checklist(title, booking.checklists[kind], saved === null ? next === kind : saved === "1", key);
  }).join("");
  return `<tr>
    <td data-label="Guest"><div><strong>${escapeHtml(booking.guest_name)}</strong><br><small>${escapeHtml(booking.guest_id)} · ${escapeHtml(booking.booked_via)}</small></div></td>
    <td data-label="Room"><div>${escapeHtml(booking.room)}</div></td>
    <td data-label="Status"><div>${statusPill(booking.status)}</div></td>
    <td data-label="Stay"><div>${escapeHtml(booking.check_in_display)}<br>to ${escapeHtml(booking.checkout_display)}</div></td>
    <td data-label="Scheduled"><div>${scheduled}</div></td>
    <td data-label="Checklists"><div>${sections}</div></td>
  </tr>`;
}

async function load() {
  const refresh = $("refresh");
  if (refresh.disabled) return;
  refresh.disabled = true;
  $("updated").textContent = "Loading bookings…";
  try {
    const [bookings, cfg] = await Promise.all([api("/api/staff/bookings"), api("/api/config")]);
    $("footer").textContent = cfg.footer;
    $("rows").innerHTML = bookings.map(renderBooking).join("");
    for (const section of $("rows").querySelectorAll("details")) {
      section.addEventListener("toggle", () => localStorage.setItem(section.dataset.key, section.open ? "1" : "0"));
    }
    const time = new Intl.DateTimeFormat("en-US", { hour: "numeric", minute: "2-digit", hour12: true });
    $("updated").textContent = bookings.length ? `Updated ${time.format(new Date())}.` : "No bookings are available.";
  } catch (err) {
    $("updated").textContent = err.message;
  } finally {
    refresh.disabled = false;
  }
}

$("refresh").addEventListener("click", load);
load();
