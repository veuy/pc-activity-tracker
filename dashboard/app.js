"use strict";

const state = { range: "today" };
let cachedApps = [];
let cachedTimeline = { labels: [], seconds: [] };

const $ = (sel) => document.querySelector(sel);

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
  const res = await fetch(url);
  return res.json();
}

async function load() {
  const r = state.range;
  try {
    const [summary, timeline, apps, status] = await Promise.all([
      fetchJSON(`/api/summary?range=${r}`),
      fetchJSON(`/api/timeline?range=${r}`),
      fetchJSON(`/api/apps?range=${r}`),
      fetchJSON("/api/status"),
    ]);
    cachedApps = apps.apps;
    cachedTimeline = timeline;
    renderSummary(summary);
    renderChart(timeline.labels, timeline.seconds);
    renderApps(cachedApps);
    renderStatus(status);
    $("#exportCsv").href = `/api/export?format=csv&range=${r}`;
    $("#exportJson").href = `/api/export?format=json&range=${r}`;
  } catch (err) {
    renderStatus({ tracking: false, paused: false });
  }
}

function renderSummary(s) {
  $("#total").textContent = fmt(s.total_seconds);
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
    load();
  });
});

$("#search").addEventListener("input", () => renderApps(cachedApps));

window.addEventListener("resize", () => renderChart(cachedTimeline.labels, cachedTimeline.seconds));

$("#autostartToggle").addEventListener("change", async (e) => {
  const res = await fetch("/api/settings", {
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
