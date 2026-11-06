"use strict";

const state = { range: "today", customStart: null, customEnd: null, sortAsc: false };
let cachedApps = [];
let cachedTimeline = { labels: [], seconds: [] };
let cachedDays = [];

const $ = (sel) => document.querySelector(sel);

// The per-launch token passed in the dashboard URL; required on every API call.
const TOKEN = new URLSearchParams(location.search).get("token") || "";

function withToken(url) {
  if (!TOKEN) return url;
  return url + (url.includes("?") ? "&" : "?") + "token=" + encodeURIComponent(TOKEN);
}

function fmt(secs) {
  secs = Math.round(secs || 0);
  const h = Math.floor(secs / 3600);
  const m = Math.floor((secs % 3600) / 60);
  const s = secs % 60;
  if (h > 0) return `${h}h ${m}m`;
  if (m > 0) return `${m}m ${s}s`;
  return `${s}s`;
}

function escapeHtml(s) {
  const map = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
  return String(s).replace(/[&<>"']/g, (c) => map[c]);
}

async function fetchJSON(url) {
  const res = await fetch(withToken(url));
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

function todayISO() {
  const d = new Date();
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

function formatDate(s) {
  const [y, m, d] = s.split("-").map(Number);
  const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  return `${months[m - 1]} ${d}, ${y}`;
}

function rangeQuery() {
  if (state.range === "custom") {
    const s = state.customStart || "";
    const e = state.customEnd || "";
    if (!s || !e) return null;
    return `custom&start=${s}&end=${e}`;
  }
  return state.range;
}

async function load() {
  const q = rangeQuery();
  updateDayPanelVisibility();
  if (q === null) {
    renderEmptyState();
    try {
      renderStatus(await fetchJSON("/api/status"));
    } catch (err) {
      renderStatus({ tracking: false, paused: false });
    }
    return;
  }
  try {
    const [summary, timeline, apps, days, status] = await Promise.all([
      fetchJSON(`/api/summary?range=${q}`),
      fetchJSON(`/api/timeline?range=${q}`),
      fetchJSON(`/api/apps?range=${q}`),
      fetchJSON(`/api/days?range=${q}`),
      fetchJSON("/api/status"),
    ]);
    cachedApps = apps.apps;
    cachedTimeline = timeline;
    renderSummary(summary);
    renderChart(timeline.labels, timeline.seconds);
    renderApps(cachedApps);
    renderDays(days.days);
    renderStatus(status);
    $("#exportCsv").href = withToken(`/api/export?format=csv&range=${q}`);
    $("#exportJson").href = withToken(`/api/export?format=json&range=${q}`);
  } catch (err) {
    renderStatus({ tracking: false, paused: false });
  }
}

function renderEmptyState() {
  cachedApps = [];
  cachedTimeline = { labels: [], seconds: [] };
  cachedDays = [];
  renderSummary({ total_seconds: 0, audio_seconds: 0, app_count: 0, top_app: null });
  renderChart([], []);
  renderApps([]);
  renderDays([]);
  $("#exportCsv").href = "#";
  $("#exportJson").href = "#";
}

function updateDayPanelVisibility() {
  $("#dayPanel").hidden = state.range !== "custom";
}

function renderSummary(s) {
  $("#total").textContent = fmt(s.total_seconds);
  $("#audioTotal").textContent = fmt(s.audio_seconds || 0);
  $("#topApp").textContent = s.top_app || "—";
  $("#appCount").textContent = s.app_count;
}

function renderApps(apps) {
  const list = $("#apps");
  list.innerHTML = "";
  const q = $("#search").value.trim().toLowerCase();
  const filtered = apps.filter((a) => a.app_name.toLowerCase().includes(q));
  $("#empty").hidden = filtered.length !== 0;
  for (const a of filtered) {
    const li = document.createElement("li");
    li.className = "app-row";
    li.innerHTML = `
      <div class="app-line">
        <span class="app-name">${escapeHtml(a.app_name)}</span>
        <span class="app-time">${fmt(a.seconds)} · ${a.percent.toFixed(1)}%</span>
      </div>
      <div class="bar"><div class="bar-fill" style="width:${Math.min(100, a.percent)}%"></div></div>
    `;
    list.appendChild(li);
  }
}

function renderDays(days) {
  cachedDays = days;
  const list = $("#days");
  list.innerHTML = "";
  const sorted = state.sortAsc ? [...days] : [...days].reverse();
  $("#daysEmpty").hidden = sorted.length !== 0;
  for (const d of sorted) {
    const li = document.createElement("li");
    li.className = "day-row";
    const top = d.apps.slice(0, 5);
    const rest = d.apps.slice(5);
    const appRow = (a) =>
      `<div class="day-app"><span class="name">${escapeHtml(a.app_name)}</span><span class="time">${fmt(a.seconds)} · ${a.percent.toFixed(0)}%</span></div>`;
    const moreButton = rest.length
      ? `<button class="day-more-btn" data-expanded="false">+${rest.length} more apps</button>`
      : "";
    li.innerHTML = `
      <div class="day-head">
        <span class="day-date">${escapeHtml(formatDate(d.date))}</span>
        <span class="day-total">${fmt(d.total_seconds)}</span>
      </div>
      <div class="day-apps">
        ${top.map(appRow).join("")}
        <div class="day-apps-more" hidden>${rest.map(appRow).join("")}</div>
        ${moreButton}
      </div>
    `;
    const btn = li.querySelector(".day-more-btn");
    if (btn) {
      btn.addEventListener("click", () => {
        const moreEl = li.querySelector(".day-apps-more");
        const expanded = btn.dataset.expanded === "true";
        moreEl.hidden = expanded;
        btn.dataset.expanded = expanded ? "false" : "true";
        btn.textContent = expanded ? `+${rest.length} more apps` : "Show less";
      });
    }
    list.appendChild(li);
  }
}

function renderStatus(s) {
  const el = $("#status");
  if (!s.tracking) {
    el.textContent = "● Stopped";
    el.className = "status stopped";
  } else if (s.paused) {
    el.textContent = "● Paused";
    el.className = "status paused";
  } else {
    el.textContent = "● Tracking";
    el.className = "status tracking";
  }
}

function roundRect(ctx, x, y, w, h, r) {
  r = Math.min(r, w / 2, h);
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + w, y, r);
  ctx.closePath();
}

function renderChart(labels, values) {
  const canvas = $("#chart");
  const ctx = canvas.getContext("2d");
  const dpr = window.devicePixelRatio || 1;
  const w = canvas.clientWidth || canvas.parentElement.clientWidth;
  const h = canvas.clientHeight || canvas.parentElement.clientHeight;
  canvas.width = w * dpr;
  canvas.height = h * dpr;
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

  ctx.clearRect(0, 0, w, h);
  if (!values.length) return;

  const max = Math.max(1, ...values);
  const n = values.length;
  const gap = 4;
  const barW = Math.max(2, (w - gap * (n - 1)) / n);
  const topPad = 8;
  const bottomPad = 18;

  values.forEach((v, i) => {
    const bh = ((h - topPad - bottomPad) * v) / max;
    const x = i * (barW + gap);
    const y = h - bottomPad - bh;
    ctx.fillStyle = "rgba(164, 19, 60, 0.85)";
    ctx.beginPath();
    roundRect(ctx, x, y, barW, Math.max(0, bh), 3);
    ctx.fill();
  });

  ctx.fillStyle = "#8b90a0";
  ctx.font = "11px system-ui, sans-serif";
  ctx.textAlign = "center";
  const step = Math.max(1, Math.ceil(n / 12));
  labels.forEach((lab, i) => {
    if (i % step === 0) {
      ctx.fillText(lab, i * (barW + gap) + barW / 2, h - 6);
    }
  });
}

document.querySelectorAll("#range button").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("#range button").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    state.range = btn.dataset.range;
    if (state.range === "custom") {
      if (!state.customStart) state.customStart = todayISO();
      if (!state.customEnd) state.customEnd = todayISO();
      $("#startDate").value = state.customStart;
      $("#endDate").value = state.customEnd;
      $("#dateRange").hidden = false;
    } else {
      $("#dateRange").hidden = true;
    }
    load();
  });
});

function activateCustomRange() {
  state.range = "custom";
  document.querySelectorAll("#range button").forEach((b) => b.classList.remove("active"));
  document.querySelector("#range button[data-range='custom']").classList.add("active");
  $("#dateRange").hidden = false;
}

$("#startDate").addEventListener("change", (e) => {
  state.customStart = e.target.value;
  activateCustomRange();
  load();
});
$("#endDate").addEventListener("change", (e) => {
  state.customEnd = e.target.value;
  activateCustomRange();
  load();
});
$("#resetDates").addEventListener("click", () => {
  state.range = "custom";
  state.customStart = "";
  state.customEnd = "";
  $("#startDate").value = "";
  $("#endDate").value = "";
  document.querySelectorAll("#range button").forEach((b) => b.classList.remove("active"));
  document.querySelector("#range button[data-range='custom']").classList.add("active");
  $("#dateRange").hidden = false;
  load();
});
$("#sortToggle").addEventListener("click", () => {
  state.sortAsc = !state.sortAsc;
  $("#sortToggle").textContent = state.sortAsc ? "Oldest first" : "Newest first";
  renderDays(cachedDays);
});

$("#search").addEventListener("input", () => renderApps(cachedApps));

window.addEventListener("resize", () => renderChart(cachedTimeline.labels, cachedTimeline.seconds));

$("#autostartToggle").addEventListener("change", async (e) => {
  const res = await fetch(withToken("/api/settings"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ autostart: e.target.checked }),
  });
  const data = await res.json();
  e.target.checked = data.autostart;
});

async function loadSettings() {
  try {
    const s = await fetchJSON("/api/settings");
    const toggle = $("#autostartToggle");
    toggle.checked = s.autostart;
    toggle.disabled = !s.available;
    $("#autostartUnavailable").hidden = s.available;
  } catch (err) { /* ignore */ }
}

loadSettings();
load();
setInterval(load, 60000);
