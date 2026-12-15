// LGC Storm Readiness: client
const TZ = "America/Toronto";
const S = { scenario: null, kind: "live", overview: null, assets: [], depot: null, type: "feeder", tiers: new Set(["very_high", "high"]),
            selected: new Set(), map: null, layer: null, depotLayer: null, briefs: [], view: "overview" };
const TIER_LABEL = { very_high: "Very high", high: "High", watch: "Watch", low: "Low" };
const TIER_COLOR = { very_high: "#B42318", high: "#D9580D", watch: "#E3B341", low: "#9CA3AF" };
const STATUS_LABEL = { PROPOSED: "Proposed", APPROVED: "Approved", ASSIGNED: "Assigned", IN_PROGRESS: "In progress", COMPLETED: "Completed", CANCELLED: "Cancelled" };

// ── formatting ─────────────────────────────────────────────
const dtf = new Intl.DateTimeFormat("en-CA", { timeZone: TZ, weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false });
const tf = new Intl.DateTimeFormat("en-CA", { timeZone: TZ, weekday: "short", hour: "2-digit", minute: "2-digit", hour12: false });
const fmtDT = (s) => s ? dtf.format(new Date(s)).replace(",", "") : "–";
const fmtT = (s) => s ? tf.format(new Date(s)).replace(",", "") : "–";
const fmtN = (n) => n == null ? "–" : Number(n).toLocaleString("en-CA");
function fmtDur(h) {
  if (h == null || isNaN(h)) return "–";
  const a = Math.abs(h);
  if (a < 1) return `${Math.round(a * 60)} min`;
  if (a < 48) { const hh = Math.floor(a), mm = Math.round((a - hh) * 60); return mm ? `${hh} h ${mm} min` : `${hh} h`; }
  return `${(a / 24).toFixed(1)} days`;
}
const rel = (h) => h == null ? "" : (h >= 0 ? `in ${fmtDur(h)}` : `${fmtDur(h)} ago`);
const hoursBetween = (a, b) => (new Date(b) - new Date(a)) / 3.6e6;
// countdowns: live = from now; replay = from the replay's "as of" time
const hrsTo = (t) => !t ? null : (S.kind === "live" ? hoursBetween(new Date(), t) : hoursBetween(S.overview.as_of, t));
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

async function api(path, opts) {
  const r = await fetch(path, opts);
  if (!r.ok) { const t = await r.text(); throw new Error(t || r.statusText); }
  return r.json();
}
function toast(msg) { const t = document.getElementById("toast"); t.textContent = msg; t.hidden = false; clearTimeout(t._h); t._h = setTimeout(() => (t.hidden = true), 3500); }

// ── navigation ─────────────────────────────────────────────
document.querySelectorAll("#nav button").forEach((b) => b.addEventListener("click", () => show(b.dataset.view)));
function show(v) {
  S.view = v;
  document.querySelectorAll("#nav button").forEach((b) => b.classList.toggle("active", b.dataset.view === v));
  document.querySelectorAll(".view").forEach((s) => s.classList.toggle("active", s.id === `view-${v}`));
  if (v === "overview" && S.map) setTimeout(() => S.map.invalidateSize(), 50);
  if (v === "workorders") loadWorkorders();
  if (v === "briefing") loadBriefs();
  if (v === "model") loadModel();
}

// ── scenario ───────────────────────────────────────────────
async function init() {
  const sc = await api("/api/scenarios");
  S.past = sc.filter((x) => x.kind === "past");
  const storm = document.getElementById("storm");
  storm.innerHTML = S.past.map((x) => `<option value="${x.id}">${esc(x.label)}</option>`).join("");
  const q = S.past.find((x) => x.id === "REPLAY_2023-04-05"); if (q) storm.value = q.id;
  storm.addEventListener("change", () => loadScenario(storm.value));
  document.querySelectorAll("#mode button").forEach((b) => b.addEventListener("click", () => {
    document.querySelectorAll("#mode button").forEach((x) => { x.classList.toggle("on", x === b); x.setAttribute("aria-pressed", x === b); });
    const past = b.dataset.m === "past"; storm.hidden = !past;
    loadScenario(past ? storm.value : "LIVE");
  }));
  initMap();
  await loadScenario("LIVE");
}

async function loadScenario(id) {
  S.scenario = id; S.depot = null; S.selected.clear(); closeDrawer();
  document.getElementById("eventbar").innerHTML = `<span class="muted">Loading…</span>`;
  const [ov, assets, tl] = await Promise.all([api(`/api/overview?scenario=${id}`), api(`/api/assets?scenario=${id}`), api(`/api/timeline?scenario=${id}`)]);
  S.overview = ov; S.assets = assets; S.kind = ov.kind; S.timeline = tl; S._fitted = false;
  setupTimeline();
  renderEventbar(); renderOutsideCrews(); renderDepots(); renderMap(); renderAssets(); refreshWoCount();
  if (S.view !== "overview") show(S.view);
}

// ── event bar ──────────────────────────────────────────────
function renderEventbar() {
  const o = S.overview, e = o.event;
  const stale = o.hours_since_scored != null && o.hours_since_scored > 7 ? `<span class="stale">Updated ${fmtDur(o.hours_since_scored)} ago</span>` : "";
  const mode = o.kind === "live" ? `<span class="mode live">Live</span>` : `<span class="mode past">Replay</span>`;
  const hToOnset = hrsTo(e.onset);
  const items = [
    [o.kind === "live" ? "Forecast as of" : "Replay shown as of", `${mode} <small>${fmtDT(o.as_of)}</small>${stale}`],
    ["Hazard", e.hazard ? esc(e.hazard) : "None forecast"],
    ["First asset affected", e.onset ? `${fmtT(e.onset)}<small>${rel(hToOnset)}</small>` : "–"],
    ["Peak", fmtT(e.peak)],
    ["Last asset clear", fmtT(e.end)],
    ["Assets at risk", `${fmtN(e.assets_at_risk)}<small>${fmtN(e.very_high)} very high, ${fmtN(e.high)} high</small>`],
    ["Customers on at-risk feeders", fmtN(e.customers_on_at_risk_feeders)],
  ];
  document.getElementById("eventbar").innerHTML = items.map(([k, v]) => `<div class="item"><span class="k">${k}</span><span class="v">${v}</span></div>`).join("");
}

// ── outside crews (director decision) ───────────────────────
function renderOutsideCrews() {
  const o = S.overview, c = o.outside_crews;
  const left = hrsTo(c.decide_by);
  const gaps = c.depot_gaps.map((g) => `${esc(g.town)} ${g.short}`).join(", ");
  const spare = c.spare_at_unaffected_depots.slice(0, 3).map((x) => `${esc(x.town)} (${x.line_crews})`).join(", ");
  let main, cls, note;
  if (c.state === "none") { main = "No outside crews needed"; cls = "ok"; note = "No assets at high or very high risk in this window."; }
  else if (c.state === "covered") { main = "Local crews are sufficient"; cls = "ok"; note = `Each affected depot has enough line crews for the expected first-24 h workload.`; }
  else if (c.state === "request") { main = `Request ${c.shortfall} outside line crew${c.shortfall > 1 ? "s" : ""}`; cls = "req";
    note = `Request by ${fmtDT(c.decide_by)} (${fmtDur(left)} left) so they arrive before the hazard.`; }
  else { main = "Too late for outside crews before the hazard"; cls = "late2";
    note = `Requested now, outside crews arrive ${fmtDT(c.arrival_if_requested_now)}: use them for restoration. Cover the ${c.shortfall}-crew gap now by moving local crews${c.spare_total ? ` (${c.spare_total} line crews at unaffected depots, nearest large: ${spare})` : ""}.`; }
  document.getElementById("outside-crews").innerHTML = `
    <div class="oc-title">Outside crews (mutual aid)</div>
    <div class="oc-main ${cls}">${main}</div>
    <dl class="oc-rows">
      <dt>Line crews needed, first 24 h</dt><dd>${fmtN(c.line_crews_needed_24h)}</dd>
      <dt>Available at affected depots</dt><dd>${fmtN(c.line_crews_available)}</dd>
      <dt>Shortfall (sum of depot gaps)</dt><dd>${fmtN(c.shortfall)}</dd>
      <dt>Request deadline</dt><dd>${c.decide_by ? fmtDT(c.decide_by) + (left > 0 ? ` <span class="${left < 12 ? "late" : ""}">(${fmtDur(left)} left)</span>` : ' <span class="late">(passed)</span>') : "–"}</dd>
    </dl>
    <div class="oc-note">${note}</div>`;
}

// ── depots ─────────────────────────────────────────────────
function renderDepots() {
  const d = S.overview.depots;
  const all = `<div class="depot ${S.depot ? "" : "sel"}" data-d="" role="button" tabindex="0"><div><div class="nm">All depots</div><div class="sub">${d.length} depots with at-risk assets</div></div><div></div><div></div></div>`;
  document.getElementById("depot-list").innerHTML = all + (d.length ? d.map((x) => {
    const pct = Math.min(100, (x.line_crews_available / Math.max(1, x.line_crews_needed)) * 100);
    return `<div class="depot ${S.depot === x.depot_id ? "sel" : ""}" data-d="${x.depot_id}" role="button" tabindex="0" aria-label="Filter to ${esc(x.town)}">
      <div><div class="nm">${x.depot_id} · ${esc(x.town)}</div><div class="sub">${x.assets} assets · starts ${fmtT(x.first_onset)} · max drive ${fmtDur(x.max_drive_h)} · ${x.work_orders_open} open orders</div></div>
      <div><div class="bar ${x.shortfall ? "short" : ""}"><i style="width:${pct}%"></i></div><div class="crews">${x.line_crews_needed} needed / ${x.line_crews_available}</div></div>
      <div class="r">${x.shortfall ? `<span class="tag short">${x.shortfall} short</span>` : `<span class="tag ok">Covered</span>`}</div></div>`;
  }).join("") : `<div class="empty">No depots affected.</div>`);
  document.querySelectorAll("#depot-list .depot").forEach((el) => {
    el.addEventListener("click", () => setDepot(el.dataset.d || null));
    el.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setDepot(el.dataset.d || null); } });
  });
}
function setDepot(d) {
  S.depot = d; renderDepots(); renderAssets(); renderMap(true);
  const chip = document.getElementById("f-depot");
  if (d) { const x = S.overview.depots.find((z) => z.depot_id === d); chip.hidden = false; chip.innerHTML = `Depot: ${esc(x ? x.town : d)} <button aria-label="Clear depot filter">×</button>`;
           chip.querySelector("button").onclick = () => setDepot(null); }
  else chip.hidden = true;
}

// ── filters ────────────────────────────────────────────────
document.querySelectorAll("#f-type button").forEach((b) => b.addEventListener("click", () => {
  S.type = b.dataset.v; document.querySelectorAll("#f-type button").forEach((x) => { x.classList.toggle("on", x === b); x.setAttribute("aria-pressed", x === b); }); renderAssets(); renderMap(); }));
document.querySelectorAll("#f-tier button").forEach((b) => b.addEventListener("click", () => {
  const v = b.dataset.v; S.tiers.has(v) ? S.tiers.delete(v) : S.tiers.add(v); b.classList.toggle("on"); b.setAttribute("aria-pressed", b.classList.contains("on")); renderAssets(); renderMap(); }));
function filtered() {
  return S.assets.filter((a) => S.tiers.has(a.tier) && (!S.depot || a.depot_id === S.depot) &&
    (S.type === "all" || (S.type === "feeder" ? a.is_feeder : !a.is_feeder)));
}

// ── asset table ────────────────────────────────────────────
function renderAssets() {
  const rows = filtered();
  document.getElementById("wl-count").textContent = `${rows.length}`;
  const tb = document.querySelector("#asset-table tbody");
  if (!rows.length) { tb.innerHTML = `<tr><td colspan="10" class="empty">No assets match these filters.</td></tr>`; updateActionbar(); return; }
  tb.innerHTML = rows.slice(0, 400).map((a) => `
    <tr data-id="${a.asset_id}" class="${S.selected.has(a.asset_id) ? "sel" : ""}" tabindex="0">
      <td class="cb"><input type="checkbox" ${S.selected.has(a.asset_id) ? "checked" : ""} aria-label="Select ${esc(a.name)}"></td>
      <td><div class="asset-nm">${esc(a.name)}</div><div class="asset-id">${a.asset_id} · ${esc(a.type)}</div></td>
      <td>${a.depot_id}</td>
      <td><span class="risk"><span class="pill ${a.tier}">${TIER_LABEL[a.tier]}</span> ${Math.round(a.p * 100)}%</span></td>
      <td>${esc(a.hazard)}</td>
      <td>${a.onset ? `${fmtT(a.onset)} <span class="muted">${rel(hrsTo(a.onset))}</span>` : '<span class="muted">–</span>'}</td>
      <td class="r">${fmtDur(a.drive_h)}</td>
      <td class="r">${fmtN(a.customers)}</td>
      <td>${a.days_since_trim > 1095 ? `<span class="tag short" title="Last trimmed ${fmtN(a.days_since_trim)} days ago">Overdue</span>` : ""}</td>
      <td>${a.work_order ? `<span class="st ${a.work_order.status}">${STATUS_LABEL[a.work_order.status]}</span> <span class="muted">${esc(a.work_order.action)}</span>` : '<span class="muted">None</span>'}</td>
    </tr>`).join("");
  tb.querySelectorAll("tr[data-id]").forEach((tr) => {
    tr.addEventListener("click", (ev) => {
      const id = tr.dataset.id;
      if (ev.target.type === "checkbox") { ev.target.checked ? S.selected.add(id) : S.selected.delete(id); tr.classList.toggle("sel", ev.target.checked); updateActionbar(); return; }
      openAsset(id);
    });
    tr.addEventListener("keydown", (ev) => { if (ev.key === "Enter") openAsset(tr.dataset.id); });
  });
  updateActionbar();
}
document.getElementById("cb-all").addEventListener("change", (e) => {
  filtered().slice(0, 400).forEach((a) => (e.target.checked ? S.selected.add(a.asset_id) : S.selected.delete(a.asset_id))); renderAssets(); });
function updateActionbar() {
  const n = S.selected.size;
  document.getElementById("sel-count").textContent = n ? `${n} selected` : "No assets selected";
  const b = document.getElementById("act-create"); b.disabled = !n; b.textContent = n ? `Create ${n} work order${n > 1 ? "s" : ""}` : "Create work orders";
  document.getElementById("act-clear").hidden = !n;
}
document.getElementById("sel-top").onclick = () => { filtered().slice(0, 10).forEach((a) => S.selected.add(a.asset_id)); renderAssets(); };
document.getElementById("act-clear").onclick = () => { S.selected.clear(); document.getElementById("cb-all").checked = false; renderAssets(); };
document.getElementById("act-create").onclick = async () => {
  const btn = document.getElementById("act-create"); btn.disabled = true;
  try {
    const r = await api("/api/workorders", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ scenario: S.scenario, asset_ids: [...S.selected], action: document.getElementById("act-type").value, note: document.getElementById("act-note").value }) });
    toast(`${r.created.length} work order${r.created.length === 1 ? "" : "s"} created` + (r.skipped_existing.length ? `, ${r.skipped_existing.length} already open` : ""));
    S.selected.clear(); document.getElementById("act-note").value = "";
    S.assets = await api(`/api/assets?scenario=${S.scenario}`); renderAssets(); refreshWoCount();
  } catch (e) { toast("Could not create work orders: " + e.message); }
  btn.disabled = false;
};

// ── map ────────────────────────────────────────────────────
function initMap() {
  S.map = L.map("map", { zoomControl: true, attributionControl: true, preferCanvas: true }).setView([45.9, -76.2], 6);
  L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}",
    { maxZoom: 16, attribution: "Esri, HERE, Garmin, OpenStreetMap contributors" }).addTo(S.map);
  L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Reference/MapServer/tile/{z}/{y}/{x}",
    { maxZoom: 16, pane: "overlayPane", opacity: 0.9 }).addTo(S.map);
  S.hazLayer = L.layerGroup().addTo(S.map);
  S.layer = L.layerGroup().addTo(S.map);
  S.depotLayer = L.layerGroup().addTo(S.map);
}
function assetState(a, t) {
  if (!a.onset) return "none";
  const on = new Date(a.onset).getTime(), en = new Date(a.end || a.onset).getTime() + 3.6e6;
  return t < on ? "upcoming" : t <= en ? "active" : "passed";
}
function renderMap(fit) {
  S.layer.clearLayers(); S.hazLayer.clearLayers();
  const rows = filtered(), t = S.t || Date.now();
  // hazard footprint for the selected hour
  (S.timeline?.points || []).forEach((p) => {
    const pt = new Date(p.ts).getTime();
    if (pt < t || pt >= t + 3.6e6 || p.lat == null) return;
    const wind = p.hazard === "Damaging wind";
    L.circle([p.lat, p.lon], { radius: 32000, stroke: true, weight: 1.5, color: wind ? "rgba(13,148,136,.8)" : "rgba(91,91,214,.85)",
      fillColor: wind ? "#0D9488" : "#5B5BD6", fillOpacity: 0.28, interactive: true })
      .bindTooltip(`<b>${esc(p.place)}</b><br>${esc(p.hazard)} ${p.kind === "forecast" ? "forecast" : "observed"} at ${fmtT(p.ts)}${p.condition ? `<br>${esc(p.condition)}` : ""}${p.gust_kmh ? `<br>Gust ${p.gust_kmh} km/h` : ""}`)
      .addTo(S.hazLayer);
  });
  const order = { watch: 0, high: 1, very_high: 2 };
  let n = { active: 0, upcoming: 0, passed: 0 };
  rows.slice().sort((a, b) => order[a.tier] - order[b.tier]).forEach((a) => {
    if (a.lat == null) return;
    const st = assetState(a, t); if (n[st] != null) n[st]++;
    const style = st === "active" ? { color: "#111", weight: 2, fillOpacity: 0.95, fillColor: TIER_COLOR[a.tier] }
               : st === "upcoming" ? { color: "#6B7280", weight: 1.5, dashArray: "3 3", fillOpacity: 0.35, fillColor: TIER_COLOR[a.tier] }
               : st === "passed" ? { color: "#fff", weight: 1, fillOpacity: 0.6, fillColor: "#C4C9D0" }
               : { color: "#fff", weight: 1, fillOpacity: 0.85, fillColor: TIER_COLOR[a.tier] };
    const m = L.circleMarker([a.lat, a.lon], { radius: 4 + Math.sqrt(Math.min(a.customers, 40000)) / 22, ...style });
    const when = st === "active" ? "Hazard in progress" : st === "upcoming" ? `Hazard starts ${fmtT(a.onset)}` : st === "passed" ? `Hazard ended ${fmtT(a.end)}` : "";
    m.bindTooltip(`<b>${esc(a.name)}</b><br>${TIER_LABEL[a.tier]} risk, ${Math.round(a.p * 100)}%<br>${esc(a.hazard)}${when ? " · " + when : ""}<br>${fmtN(a.customers)} customers`);
    m.on("click", () => openAsset(a.asset_id));
    m.addTo(S.layer);
  });
  const stat = document.getElementById("tl-stat");
  if (stat) stat.textContent = `${n.active} under hazard now · ${n.upcoming} upcoming · ${n.passed} passed`;
  if (fit || !S._fitted) {
    const pts = rows.filter((a) => a.lat != null).map((a) => [a.lat, a.lon]);
    if (pts.length) { S.map.fitBounds(pts, { padding: [60, 30], maxZoom: 9 }); S._fitted = true; }
  }
}

// ── time slider ────────────────────────────────────────────
function setupTimeline() {
  const tl = S.timeline, r = document.getElementById("tl-range");
  stopPlay();
  S.t0 = new Date(tl.start).getTime(); S.t1 = new Date(tl.end).getTime();
  const steps = Math.max(1, Math.round((S.t1 - S.t0) / 3.6e6));
  r.max = steps;
  const nowIdx = S.kind === "live" ? Math.min(steps, Math.max(0, Math.round((Date.now() - S.t0) / 3.6e6))) : 0;
  r.value = nowIdx; setTime(nowIdx, false);
  document.getElementById("tl-start").textContent = fmtDT(tl.start);
  document.getElementById("tl-end").textContent = fmtDT(tl.end);
  document.getElementById("tl-kind").textContent = S.kind === "live" ? "forecast" : "observed (replay)";
}
function setTime(idx, redraw = true) {
  S.t = S.t0 + idx * 3.6e6;
  const d = new Date(S.t), rel_ = S.kind === "live" ? rel(hoursBetween(new Date(), d)) : `+${fmtDur((S.t - S.t0) / 3.6e6)} from replay start`;
  document.getElementById("tl-time").textContent = fmtDT(d.toISOString());
  document.getElementById("tl-kind").textContent = (S.kind === "live" ? "forecast" : "observed") + (rel_ ? ` · ${rel_}` : "");
  if (redraw) renderMap();
}
document.getElementById("tl-range").addEventListener("input", (e) => setTime(+e.target.value));
document.getElementById("tl-reset").addEventListener("click", () => { stopPlay(); setupTimeline(); renderMap(); });
document.getElementById("tl-play").addEventListener("click", () => (S.timer ? stopPlay() : startPlay()));
function startPlay() {
  const r = document.getElementById("tl-range"); if (+r.value >= +r.max) r.value = 0;
  document.getElementById("tl-play").textContent = "Pause";
  S.timer = setInterval(() => { if (+r.value >= +r.max) return stopPlay(); r.value = +r.value + 1; setTime(+r.value); }, 650);
}
function stopPlay() { clearInterval(S.timer); S.timer = null; const b = document.getElementById("tl-play"); if (b) b.textContent = "Play"; }

// ── asset drawer ───────────────────────────────────────────
async function openAsset(id) {
  const d = document.getElementById("drawer"), inner = document.getElementById("drawer-inner");
  d.classList.add("open"); d.setAttribute("aria-hidden", "false"); inner.innerHTML = `<div class="spinner">Loading asset…</div>`;
  const a = await api(`/api/asset?scenario=${S.scenario}&asset_id=${encodeURIComponent(id)}`);
  const maxC = Math.max(0.001, ...a.drivers.map((x) => x.contribution || 0));
  inner.innerHTML = `
    <div class="d-head"><div><h2>${esc(a.name)}</h2><div class="sub">${esc(a.type)} · ${a.asset_id} · ${esc(a.region || "")}</div></div>
      <button class="close" aria-label="Close" onclick="closeDrawer()">×</button></div>
    <div style="margin-top:10px"><span class="pill ${a.tier}">${TIER_LABEL[a.tier]} risk</span> <b style="margin-left:6px">${Math.round(a.p * 100)}%</b> <span class="muted">chance of outage in this window</span></div>
    <div class="quick"><button data-a="PRE_STAGE_CREW">Position crew</button><button data-a="PATROL">Patrol</button><button data-a="VEGETATION_CLEAR">Clear vegetation</button><button data-a="INSPECT">Inspect</button></div>
    <div class="d-sec"><h4>Timing</h4>${timeline(a)}
      <dl class="kv"><dt>Hazard starts</dt><dd>${fmtDT(a.onset)} <span class="muted">${rel(hrsTo(a.onset))}</span></dd>
        <dt>Peak</dt><dd>${fmtDT(a.peak)}</dd><dt>Ends</dt><dd>${fmtDT(a.end)}</dd>
        <dt>Drive from depot</dt><dd>${fmtDur(a.drive_h)} from ${esc(a.depot_town || a.depot_id)} (${a.depot_id})</dd>
        <dt>Typical restoration</dt><dd>${fmtDur(a.expected_restoration_h)} if it fails</dd></dl></div>
    <div class="d-sec"><h4>What drives the outage chance</h4><div class="muted" style="margin-bottom:6px">Percentage points each hazard adds to the outage chance.</div>
      ${a.drivers.map((x) => `<div class="drv"><span>${x.hazard}</span><div class="bar"><i style="width:${Math.round(((x.contribution || 0) / maxC) * 100)}%"></i></div><span class="r muted">+${Math.round((x.contribution || 0) * 100)}</span></div>`).join("")}
      <h4 style="margin-top:14px">Conditions at this asset</h4><dl class="kv"><dt>Freezing rain duration</dt><dd>${a.freezing_rain_h ?? 0} h</dd><dt>Max gust</dt><dd>${a.gust_kmh ?? "–"} km/h</dd>
        <dt>Fire hotspots within 10 km</dt><dd>${a.fire_hotspots_10km}</dd><dt>River level</dt><dd>${a.river_percentile != null ? Math.round(a.river_percentile * 100) + "th percentile" : "–"}</dd></dl></div>
    <div class="d-sec"><h4>Asset</h4><dl class="kv"><dt>Customers</dt><dd>${fmtN(a.customers)}</dd><dt>Critical facilities</dt><dd>${a.critical_facilities}</dd>
      <dt>Voltage</dt><dd>${a.voltage_kv ? a.voltage_kv + " kV" : "–"}</dd><dt>Last vegetation trim</dt><dd>${a.days_since_trim != null ? fmtN(a.days_since_trim) + " days ago" + (a.days_since_trim > 1095 ? ' <span class="tag short">Overdue</span>' : "") : "–"}</dd></dl></div>
    <div class="d-sec"><h4>Work orders</h4>
      ${a.work_orders.length ? `<table class="grid"><tbody>${a.work_orders.map((w) => `<tr><td>${w.id}</td><td>${esc(w.action)}</td><td><span class="st ${w.status}">${STATUS_LABEL[w.status]}</span></td><td class="muted">${w.crew || ""}</td></tr>`).join("")}</tbody></table>` : `<div class="muted">No work orders yet.</div>`}
</div>`;
  inner.querySelectorAll(".quick button").forEach((b) => b.addEventListener("click", async () => {
    const r = await api("/api/workorders", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ scenario: S.scenario, asset_ids: [a.asset_id], action: b.dataset.a }) });
    toast(r.created.length ? `Work order ${r.created[0]} created` : "An open work order of this type already exists");
    S.assets = await api(`/api/assets?scenario=${S.scenario}`); renderAssets(); refreshWoCount(); openAsset(a.asset_id);
  }));
}
function closeDrawer() { const d = document.getElementById("drawer"); d.classList.remove("open"); d.setAttribute("aria-hidden", "true"); }
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeDrawer(); });

function timeline(a) {
  if (!a.onset || !a.as_of) return "";
  const t0 = new Date(a.as_of).getTime(), on = new Date(a.onset).getTime(), en = new Date(a.end || a.onset).getTime() + 3.6e6;
  const arrive = t0 + (a.drive_h || 0) * 3.6e6, lo = Math.min(t0, on) - 3.6e6, hi = Math.max(en, arrive) + 3.6e6;
  const x = (t) => 10 + ((t - lo) / (hi - lo)) * 380;
  return `<svg class="tl" viewBox="0 0 400 64" role="img" aria-label="Timeline">
    <rect x="${x(t0)}" y="10" width="${Math.max(2, x(arrive) - x(t0))}" height="12" rx="3" fill="#1F7A3E"/>
    <text x="${x(t0)}" y="8" font-size="10" fill="#4B5563">Crew drive</text>
    <rect x="${x(on)}" y="32" width="${Math.max(2, x(en) - x(on))}" height="12" rx="3" fill="#0B5CAD"/>
    <text x="${x(on)}" y="58" font-size="10" fill="#4B5563">Hazard ${fmtT(a.onset)} to ${fmtT(a.end)}</text>
    <line x1="${x(t0)}" x2="${x(t0)}" y1="4" y2="50" stroke="#111" stroke-dasharray="3 3"/>
  </svg>`;
}

// ── work orders ────────────────────────────────────────────
async function refreshWoCount() {
  const r = await api(`/api/workorders?scenario=${S.scenario}`); document.getElementById("nav-wo-count").textContent = r.summary.open || "";
  return r;
}
async function loadWorkorders() {
  const tb = document.querySelector("#wo-table tbody"), stats = document.getElementById("wo-stats");
  tb.innerHTML = `<tr><td colspan="9" class="spinner">Loading work orders…</td></tr>`;
  let r;
  try { r = await refreshWoCount(); }
  catch (e) { tb.innerHTML = `<tr><td colspan="9" class="empty">Could not load work orders. <button class="link" onclick="loadWorkorders()">Retry</button></td></tr>`; return; }
  const s = r.summary;
  stats.innerHTML = [["Open", s.open], ["Assigned to a crew", s.assigned], ["Completed", s.completed],
    ["Median time from creation to crew assigned", s.median_create_to_assign_h != null ? fmtDur(s.median_create_to_assign_h) : "–"]]
    .map(([k, v]) => `<div class="stat"><div class="k">${k}</div><div class="v">${v}</div></div>`).join("");
  const dsel = document.getElementById("wo-depot"), ssel = document.getElementById("wo-status");
  const deps = [...new Set(r.items.map((w) => w.depot_id))].sort();
  const keep = dsel.value; dsel.innerHTML = `<option value="">All depots</option>` + deps.map((d) => `<option ${d === keep ? "selected" : ""}>${d}</option>`).join("");
  dsel.onchange = ssel.onchange = () => loadWorkorders();
  const items = r.items.filter((w) => (!dsel.value || w.depot_id === dsel.value) &&
    (ssel.value === "" || (ssel.value === "open" ? !["COMPLETED", "CANCELLED"].includes(w.status) : w.status === ssel.value)));
  if (!items.length) { tb.innerHTML = `<tr><td colspan="9" class="empty">No work orders match. Create them from the at-risk asset list on the Overview.</td></tr>`; return; }
  const now = Date.now();
  tb.innerHTML = items.map((w) => {
    const toAssign = w.assigned_at ? fmtDur(hoursBetween(w.created_at, w.assigned_at)) : (["COMPLETED", "CANCELLED"].includes(w.status) ? "–" : `not yet, open ${fmtDur((now - new Date(w.created_at)) / 3.6e6)}`);
    const origin = w.created_by === "risk-engine" ? "Suggested by risk model" : esc(w.created_by);
    return `<tr data-id="${w.id}" data-depot="${w.depot_id}">
      <td>${w.id}</td><td><div class="asset-nm">${esc(w.asset)}</div><div class="asset-id">${w.asset_id}</div></td><td>${w.depot_id}</td>
      <td>${esc(w.action)}</td><td><span class="st ${w.status}">${STATUS_LABEL[w.status]}</span></td><td>${w.crew || '<span class="muted">–</span>'}</td>
      <td>${fmtDT(w.created_at)}<div class="asset-id">${origin}</div></td><td>${toAssign}</td>
      <td>${w.next_statuses.length ? `<div class="wo-upd"><select class="nx" aria-label="Next status">${w.next_statuses.map((n) => `<option value="${n}">${STATUS_LABEL[n]}</option>`).join("")}</select>
        <select class="crew" hidden aria-label="Crew"></select><button class="primary small go">Save</button></div>` : ""}</td></tr>`;
  }).join("");
  tb.querySelectorAll("tr[data-id]").forEach((tr) => {
    const nx = tr.querySelector(".nx"); if (!nx) return;
    const crewSel = tr.querySelector(".crew");
    const toggleCrew = async () => {
      if (nx.value === "ASSIGNED") {
        if (!crewSel.options.length) { const cs = await api(`/api/crews?depot_id=${tr.dataset.depot}`);
          crewSel.innerHTML = cs.filter((c) => c.type !== "Inspection").map((c) => `<option value="${c.crew_id}" ${c.busy ? "disabled" : ""}>${c.crew_id} · ${c.type}${c.busy ? " (busy)" : ""}</option>`).join(""); }
        crewSel.hidden = false;
      } else crewSel.hidden = true;
    };
    nx.addEventListener("change", toggleCrew); toggleCrew();
    tr.querySelector(".go").addEventListener("click", async () => {
      try {
        await api(`/api/workorders/${tr.dataset.id}/status`, { method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ status: nx.value, crew_id: nx.value === "ASSIGNED" ? crewSel.value : null }) });
        toast(`${tr.dataset.id}: ${STATUS_LABEL[nx.value]}`); loadWorkorders(); S.assets = await api(`/api/assets?scenario=${S.scenario}`); renderAssets();
      } catch (e) { toast("Update failed: " + e.message); }
    });
  });
}

// ── briefing ───────────────────────────────────────────────
async function loadBriefs() {
  const list = document.getElementById("brief-list"), body = document.getElementById("brief-body");
  list.innerHTML = `<div class="spinner">Loading…</div>`; body.innerHTML = "";
  try { S.briefs = await api(`/api/briefs?scenario=${S.scenario}`); }
  catch (e) { list.innerHTML = `<div class="empty">Could not load briefings. <button class="link" onclick="loadBriefs()">Retry</button></div>`; return; }
  if (!S.briefs.length) { list.innerHTML = `<div class="empty">No briefings for this scenario yet. They are generated after each scoring run.</div>`; return; }
  list.innerHTML = `<div class="panel-head"><h3>Regions</h3><span class="muted">assets at risk</span></div>` +
    S.briefs.map((b, i) => `<div class="it" data-i="${i}" role="button" tabindex="0"><span>${esc(b.region)}</span><span class="muted">${b.at_risk}</span></div>`).join("");
  list.querySelectorAll(".it").forEach((el) => { el.addEventListener("click", () => openBrief(+el.dataset.i)); el.addEventListener("keydown", (e) => { if (e.key === "Enter") openBrief(+el.dataset.i); }); });
  openBrief(0);
}
function openBrief(i) {
  document.querySelectorAll("#brief-list .it").forEach((el) => el.classList.toggle("sel", +el.dataset.i === i));
  const b = S.briefs[i];
  document.getElementById("brief-body").innerHTML = `<h3>${esc(b.region)}</h3><div class="meta"><span class="ai-label">AI-generated</span>Written ${fmtDT(b.generated_at)} from this region's risk scores, crews and timing only. Check before acting.</div>${marked.parse(b.brief_md || "")}`;
}

// ── ask ────────────────────────────────────────────────────
const EXAMPLES = ["Which depots have a line-crew shortfall in the live forecast?", "Which 10 feeders have the highest chance of outage right now, and when does the hazard start for each?",
  "Which depots would have needed outside crews in the March 2025 Ontario ice storm?", "What were the 5 worst outage days in the history and their causes?"];
document.getElementById("ask-examples").innerHTML = EXAMPLES.map((e) => `<button type="button">${esc(e)}</button>`).join("");
document.querySelectorAll("#ask-examples button").forEach((b) => b.addEventListener("click", () => { document.getElementById("ask-q").value = b.textContent; document.getElementById("ask-form").requestSubmit(); }));
document.getElementById("ask-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const qv = document.getElementById("ask-q").value.trim(); if (!qv) return;
  const out = document.getElementById("ask-out"); out.innerHTML = `<div class="spinner">Working on it…</div>`;
  try {
    const r = await api("/api/ask", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ question: qv }) });
    out.innerHTML = `${r.description ? `<div class="ans">${esc(r.description)}</div>` : ""}${r.text ? `<div class="ans">${marked.parse(r.text)}</div>` : ""}
      ${r.columns.length ? `<div class="tablewrap" style="max-height:420px"><table class="grid"><thead><tr>${r.columns.map((c) => `<th>${esc(c)}</th>`).join("")}</tr></thead>
      <tbody>${r.rows.map((row) => `<tr>${row.map((v) => `<td>${esc(v)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>` : ""}
      ${r.sql ? `<details><summary>Query used</summary><pre>${esc(r.sql)}</pre></details>` : ""}`;
  } catch (err) { out.innerHTML = `<div class="empty">Could not answer: ${esc(err.message)}</div>`; }
});

// ── model check ────────────────────────────────────────────
async function loadModel() {
  const tb = document.querySelector("#model-table tbody"); tb.innerHTML = `<tr><td colspan="5" class="spinner">Loading…</td></tr>`;
  try {
    const r = await api("/api/model");
    const pct = (v) => `${Math.round(parseFloat(v) * 100)}%`;
    tb.innerHTML = r.map((x) => `<tr><td>${esc(x.event)}</td><td>${x.event_date}</td><td class="r">${fmtN(x.assets_failed)}</td>
      <td class="r">${pct(x.model_top10pct_recall)}</td><td class="r">${pct(x.baseline_top10pct_recall)}</td></tr>`).join("");
  } catch (e) { tb.innerHTML = `<tr><td colspan="5" class="empty">${esc(e.message)}</td></tr>`; }
}

init().catch((e) => { document.getElementById("eventbar").innerHTML = `<span class="late">Could not load data: ${esc(e.message)}</span>`; });
