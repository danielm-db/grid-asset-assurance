// LGC Storm Readiness: client. The assistant is the primary interface; every change flows through a confirmed proposal.
const TZ = "America/Toronto";
const S = { scenario: "LIVE", kind: "live", overview: null, readiness: null, assets: [], orders: [], depot: null, type: "feeder",
            tiers: new Set(["very_high", "high"]), woFilter: "all", selected: new Set(), woSelected: new Set(), history: [], busy: false,
            map: null, layer: null, hazLayer: null, timeline: null, t: null, briefs: [], tab: "assets" };
const TIER_LABEL = { very_high: "Very high", high: "High", watch: "Watch", low: "Low", CRITICAL: "Very high", HIGH: "High", ELEVATED: "Watch", LOW: "Low" };
const TIER_COLOR = { very_high: "#B42318", high: "#EA580C", watch: "#E3B341", low: "#9CA3AF" };
const STATUS_LABEL = { PROPOSED: "Proposed", APPROVED: "Approved", ASSIGNED: "Assigned", IN_PROGRESS: "In progress", COMPLETED: "Completed", CANCELLED: "Cancelled" };
const NEXT_VERB = { APPROVED: "Approve", ASSIGNED: "Assign crew", IN_PROGRESS: "Start", COMPLETED: "Complete" };
const ACTION_LABEL = { PRE_STAGE_CREW: "Position crew", VEGETATION_CLEAR: "Clear vegetation", PATROL: "Patrol", INSPECT: "Inspect", PROTECT_ASSET: "Protect asset" };

// ── formatting ─────────────────────────────────────────────
const dtf = new Intl.DateTimeFormat("en-CA", { timeZone: TZ, weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false });
const tf = new Intl.DateTimeFormat("en-CA", { timeZone: TZ, weekday: "short", hour: "2-digit", minute: "2-digit", hour12: false });
const fmtDT = (s) => s ? dtf.format(new Date(s)).replace(",", "") : "–";
const fmtT = (s) => s ? tf.format(new Date(s)).replace(",", "") : "–";
const fmtN = (n) => n == null || isNaN(n) ? "–" : Number(n).toLocaleString("en-CA");
const fmtC = (n) => n == null ? "–" : n >= 1e6 ? `C$${(n / 1e6).toFixed(1)}M` : n >= 1e3 ? `C$${Math.round(n / 1e3)}k` : `C$${Math.round(n)}`;
function fmtDur(h) {
  if (h == null || isNaN(h)) return "–";
  const a = Math.abs(h);
  if (a < 1) return `${Math.round(a * 60)} min`;
  if (a < 48) { const hh = Math.floor(a), mm = Math.round((a - hh) * 60); return mm ? `${hh} h ${mm} min` : `${hh} h`; }
  return `${(a / 24).toFixed(1)} days`;
}
const rel = (h) => h == null ? "" : (h >= 0 ? `in ${fmtDur(h)}` : `${fmtDur(h)} ago`);
const hoursBetween = (a, b) => (new Date(b) - new Date(a)) / 3.6e6;
const hrsTo = (t) => !t ? null : (S.kind === "live" ? hoursBetween(new Date(), t) : hoursBetween(S.overview.as_of, t));
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const md = (s) => DOMPurify.sanitize(marked.parse(String(s || "")));

async function api(path, opts) {
  const r = await fetch(path, opts);
  if (!r.ok) { let t = await r.text(); try { t = JSON.parse(t).detail || t; } catch (e) {} throw new Error(t || r.statusText); }
  const ct = r.headers.get("content-type") || "";
  return ct.includes("json") ? r.json() : r.text();
}
const post = (path, body) => api(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) });
function toast(msg) { const t = document.getElementById("toast"); t.textContent = msg; t.hidden = false; clearTimeout(t._h); t._h = setTimeout(() => (t.hidden = true), 4000); }

// ── boot ───────────────────────────────────────────────────
async function init() {
  const [sc, me] = await Promise.all([api("/api/scenarios"), api("/api/me").catch(() => ({}))]);
  document.getElementById("user").textContent = me.user || "";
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
  S.scenario = id; S.depot = null; S.selected.clear(); S.woSelected.clear(); S.history = []; closeDrawer();
  document.getElementById("thread").innerHTML = "";
  document.getElementById("event").innerHTML = `<span class="muted">Loading…</span>`;
  const [ov, assets, tl, rd] = await Promise.all([api(`/api/overview?scenario=${id}`), api(`/api/assets?scenario=${id}`),
    api(`/api/timeline?scenario=${id}`), api(`/api/readiness?scenario=${id}`)]);
  S.overview = ov; S.assets = assets; S.kind = ov.kind; S.timeline = tl; S.readiness = rd; S._fitted = false;
  document.getElementById("training-banner").hidden = !ov.training;
  setupTimeline(); renderAll(); loadOrders();
  greet();
}
async function refreshData(opts = {}) {
  const [ov, assets, rd] = await Promise.all([api(`/api/overview?scenario=${S.scenario}`), api(`/api/assets?scenario=${S.scenario}`), api(`/api/readiness?scenario=${S.scenario}`)]);
  const before = S.readiness; S.overview = ov; S.assets = assets; S.readiness = rd;
  renderAll(); await loadOrders();
  if (opts.bump && before && rd.coverage_pct !== before.coverage_pct) document.getElementById("readiness").classList.add("bump");
  setTimeout(() => document.getElementById("readiness").classList.remove("bump"), 1300);
}
function renderAll() { renderHeader(); renderEvent(); renderReadiness(); renderOutsideCrews(); renderDepots(); renderMap(); renderAssets(); renderContext(); renderSuggestions(); }

// ── header / event / readiness ─────────────────────────────
function renderHeader() {
  const o = S.overview;
  const stale = o.hours_since_data != null && o.hours_since_data > 7 ? `<span class="stale">data ${fmtDur(o.hours_since_data)} old</span>` : "";
  document.getElementById("asof").innerHTML = `${o.kind === "live" ? "Forecast as of" : "Replay shown as of"} <b>${fmtDT(o.as_of)}</b> ET${stale}`;
}
function renderEvent() {
  const e = S.overview.event, h = hrsTo(e.onset);
  const items = [["Hazard", e.hazard ? esc(e.hazard) : "None forecast", ""],
    ["First asset affected", e.onset ? `${fmtT(e.onset)}<small>${rel(h)}</small>` : "–", ""],
    ["Peak", fmtT(e.peak), ""], ["Last asset clear", fmtT(e.end), ""],
    ["At risk", `${fmtN(e.assets_at_risk)}<small>assets</small>`, `${fmtN(e.customers_on_at_risk_feeders)} customers on at-risk feeders`]];
  document.getElementById("event").innerHTML = items.map(([k, v, s]) => `<div class="kv-item"><span class="k">${k}</span><span class="v">${v}</span>${s ? `<span class="s">${s}</span>` : ""}</div>`).join("");
}
function renderReadiness() {
  const r = S.readiness;
  const cov = `<div class="kv-item cov" title="Share of at-risk exposure (expected customer outage hours) on assets with a crew assigned that can arrive before the hazard starts. Light green: approved but no crew yet.">
      <span class="k">Crew coverage before hazard</span><span class="v">${r.coverage_pct}%<small>${r.assets_ready} of ${r.assets_at_risk} assets</small></span>
      <div class="covbar"><span class="ready" style="width:${Math.min(100, r.coverage_pct)}%"></span><span class="planned" style="left:${Math.min(100, r.coverage_pct)}%;width:${Math.min(100 - r.coverage_pct, r.planned_pct)}%"></span></div>
      <span class="s">+${r.planned_pct}% approved, awaiting crew</span></div>`;
  const items = [
    ["Customers readied", fmtN(r.customers_ready), `of ${fmtN(r.customers_at_risk)} at risk`, "Customers on at-risk feeders with a crew in place before onset"],
    ["Customer-hours avoided (est.)", fmtN(r.est_outage_hours_avoided), `${fmtC(r.est_cost_avoided_cad)} value to customers`,
      "Exposure on readied assets × planning factor of the action (position crew 30%, clear vegetation 30%, protect 25%, patrol/inspect 10%) × C$4.20 per kWh"],
    ["Crews staged", `${fmtN(r.crews_staged_before_onset)} / ${fmtN(r.crews_needed)}`, "before onset / needed", "Line crews on positioning orders arriving before onset, vs crews needed in the first 24 h"],
    ["Order to crew", r.training ? "n/a" : r.assign_h_median != null ? fmtDur(r.assign_h_median) : "–", r.training ? "not measured in training" : r.assign_h_p90 != null ? `median · p90 ${fmtDur(r.assign_h_p90)}` : "median",
      "Time from work order creation to crew assignment"],
    ["Waiting for crew", fmtN(r.unassigned_open), r.oldest_unassigned_h != null ? `oldest ${fmtDur(r.oldest_unassigned_h)}` : "", "Approved orders with no crew yet"]];
  document.getElementById("readiness").innerHTML = cov + items.map(([k, v, s, t]) => `<div class="kv-item" title="${esc(t)}"><span class="k">${k}</span><span class="v">${v}</span><span class="s">${s}</span></div>`).join("");
}

// ── outside crews & depots ─────────────────────────────────
function renderOutsideCrews() {
  const o = S.overview, c = o.outside_crews, left = hrsTo(c.decide_by);
  const gaps = c.depot_gaps.slice(0, 3).map((g) => `${esc(g.town)} ${g.short}`).join(", ") + (c.depot_gaps.length > 3 ? `, and ${c.depot_gaps.length - 3} more` : "");
  const near = c.spare_at_unaffected_depots.slice(0, 3).map((x) => `${esc(x.town)} ${x.line_crews} (${fmtDur(x.drive_h)})`).join(", ");
  let main, cls, note, ask;
  if (c.state === "none") { main = "No outside crews needed"; cls = "ok"; note = "No assets at high or very high risk in this window."; }
  else if (c.state === "covered") { main = "Local crews are sufficient"; cls = "ok"; note = "Every affected depot has the line crews it needs for the first 24 h."; }
  else if (c.state === "request") { main = `Request ${c.shortfall} outside line crew${c.shortfall > 1 ? "s" : ""}`; cls = "req";
    note = `Request by ${fmtDT(c.decide_by)} (${fmtDur(left)} left): crews need ~${c.lead_time_h} h, plus a ${c.buffer_h} h safety buffer.${c.surplus_at_covered_depots ? ` Moving the ${c.surplus_at_covered_depots} spare crews from covered depots first would cut the request to ${c.net_shortfall_if_surplus_moved}.` : ""}`; ask = `Draft the outside crew request for ${c.shortfall} line crews: which depots and why`; }
  else { main = "Too late for outside crews before the hazard"; cls = "late2";
    note = `Requested now they arrive ${fmtDT(c.arrival_if_requested_now)}: use them for restoration. Cover the gap now with local crews${near ? `, nearest: ${near}` : ""}.`;
    ask = `Cover the ${c.shortfall}-crew gap (${gaps}) by moving the nearest spare local line crews`; }
  document.getElementById("outside-crews").innerHTML = `<div class="oc-title">Outside crews (mutual aid)</div><div class="oc-main ${cls}">${main}</div>
    <dl class="oc-rows"><dt>Needed, first ${c.window_h} h of event</dt><dd>${fmtN(c.line_crews_needed_24h)} line crews</dd>
      <dt>Available at affected depots</dt><dd>${fmtN(c.line_crews_available)}${c.surplus_at_covered_depots ? ` <span class="muted">(${c.surplus_at_covered_depots} spare at covered depots)</span>` : ""}</dd>
      <dt>Short (sum of depot gaps)</dt><dd>${fmtN(c.shortfall)}${gaps ? ` <span class="muted">${gaps}</span>` : ""}</dd>
      <dt>Request deadline</dt><dd>${c.decide_by ? fmtDT(c.decide_by) + (left > 0 ? ` <span class="${left < 12 ? "late" : ""}">(${fmtDur(left)} left)</span>` : ' <span class="late">(passed)</span>') : "–"}</dd></dl>
    <div class="oc-note">${note}${ask ? `<br><button class="ghost-dark small" data-ask="${esc(ask)}">Ask the assistant to plan this</button>` : ""}</div>`;
  const b = document.querySelector("#outside-crews [data-ask]"); if (b) b.onclick = () => send(b.dataset.ask);
}
function renderDepots() {
  const d = S.overview.depots;
  const all = `<div class="depot ${S.depot ? "" : "sel"}" data-d="" role="button" tabindex="0"><div><div class="nm">All depots</div><div class="sub">${d.length} with at-risk assets</div></div><div></div><div></div></div>`;
  document.getElementById("depot-list").innerHTML = all + (d.length ? d.map((x) => {
    const pct = Math.min(100, (x.line_crews_available / Math.max(1, x.line_crews_needed)) * 100);
    const moved = x.line_crews_borrowed ? ` +${x.line_crews_borrowed} borrowed` : x.line_crews_lent ? ` −${x.line_crews_lent} lent` : "";
    return `<div class="depot ${S.depot === x.depot_id ? "sel" : ""}" data-d="${x.depot_id}" role="button" tabindex="0">
      <div><div class="nm">${x.depot_id} · ${esc(x.town)}</div><div class="sub">${x.assets} assets · starts ${fmtT(x.first_onset)} · ${x.work_orders_open} open</div></div>
      <div><div class="bar ${x.shortfall ? "short" : ""}"><i style="width:${pct}%"></i></div><div class="crews">${x.line_crews_needed} / ${x.line_crews_available}${moved}</div></div>
      <div class="r">${x.shortfall ? `<span class="tag short">${x.shortfall} short</span>` : `<span class="tag ok">Covered</span>`}</div></div>`;
  }).join("") : `<div class="empty">No depots affected.</div>`);
  document.querySelectorAll("#depot-list .depot").forEach((el) => {
    el.onclick = () => setDepot(el.dataset.d || null);
    el.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setDepot(el.dataset.d || null); } };
  });
}
function setDepot(d) {
  S.depot = d; pruneSelection(); renderDepots(); renderAssets(); renderMap(true); renderContext(); renderSuggestions();
  const chip = document.getElementById("f-depot");
  if (d) { const x = S.overview.depots.find((z) => z.depot_id === d); chip.hidden = false; chip.innerHTML = `${d} · ${esc(x ? x.town : "")} <button aria-label="Clear depot filter">×</button>`;
           chip.querySelector("button").onclick = () => setDepot(null); }
  else chip.hidden = true;
}

// ── asset list ─────────────────────────────────────────────
function bindSeg(id, onPick, multi) {
  document.querySelectorAll(`#${id} button`).forEach((b) => b.addEventListener("click", () => {
    if (multi) { b.classList.toggle("on"); b.setAttribute("aria-pressed", b.classList.contains("on")); }
    else document.querySelectorAll(`#${id} button`).forEach((x) => { x.classList.toggle("on", x === b); x.setAttribute("aria-pressed", x === b); });
    onPick(b.dataset.v, b.classList.contains("on")); pruneSelection(); renderAssets(); renderMap();
  }));
}
bindSeg("f-type", (v) => (S.type = v));
bindSeg("f-tier", (v, on) => (on ? S.tiers.add(v) : S.tiers.delete(v)), true);
bindSeg("f-wo", (v) => (S.woFilter = v));
function filtered() {
  return S.assets.filter((a) => S.tiers.has(a.tier) && (!S.depot || a.depot_id === S.depot) &&
    (S.type === "all" || (S.type === "feeder" ? a.is_feeder : !a.is_feeder)) && (S.woFilter === "all" || !a.work_order));
}
function pruneSelection() { const vis = new Set(filtered().map((a) => a.asset_id)); [...S.selected].forEach((id) => { if (!vis.has(id)) S.selected.delete(id); }); }
function renderAssets() {
  const rows = filtered();
  document.getElementById("c-assets").textContent = rows.length;
  const tb = document.querySelector("#asset-table tbody");
  if (!rows.length) { tb.innerHTML = `<tr><td colspan="9" class="empty">No assets match these filters.</td></tr>`; updateSel(); return; }
  tb.innerHTML = rows.slice(0, 400).map((a) => `
    <tr data-id="${a.asset_id}" class="${S.selected.has(a.asset_id) ? "sel" : ""}" tabindex="0">
      <td class="cb"><input type="checkbox" ${S.selected.has(a.asset_id) ? "checked" : ""} aria-label="Select ${esc(a.name)}"></td>
      <td><div class="asset-nm">${esc(a.name)}${a.days_since_trim > 1095 ? ` <span class="tag short" title="Last trimmed ${fmtN(a.days_since_trim)} days ago">Trim overdue</span>` : ""}</div><div class="asset-id">${a.asset_id} · ${esc(a.type)}</div></td>
      <td>${a.depot_id}</td>
      <td><span class="pill ${a.tier}">${TIER_LABEL[a.tier]}</span> ${Math.round(a.p * 100)}%</td>
      <td>${a.onset ? `${fmtT(a.onset)} <span class="muted">${rel(hrsTo(a.onset))}</span>` : '<span class="muted">–</span>'}</td>
      <td class="r">${fmtDur(a.drive_h)}</td><td class="r">${fmtN(a.customers)}</td><td class="r">${fmtN(a.expected_customer_hours)}</td>
      <td>${a.work_order ? `<span class="st ${a.work_order.status}">${STATUS_LABEL[a.work_order.status]}</span> <span class="muted">${esc(a.work_order.action)}${a.work_order.crew ? " · " + a.work_order.crew : ""}</span>` : '<span class="muted">None</span>'}</td>
    </tr>`).join("");
  tb.querySelectorAll("tr[data-id]").forEach((tr) => {
    tr.addEventListener("click", (ev) => {
      const id = tr.dataset.id;
      if (ev.target.type === "checkbox") { ev.target.checked ? S.selected.add(id) : S.selected.delete(id); tr.classList.toggle("sel", ev.target.checked); updateSel(); return; }
      openAsset(id);
    });
    tr.addEventListener("keydown", (ev) => { if (ev.key === "Enter") openAsset(tr.dataset.id); });
  });
  updateSel();
}
document.getElementById("cb-all").addEventListener("change", (e) => { filtered().slice(0, 400).forEach((a) => (e.target.checked ? S.selected.add(a.asset_id) : S.selected.delete(a.asset_id))); renderAssets(); });
document.getElementById("sel-top").onclick = () => { filtered().filter((a) => !a.work_order).slice(0, 10).forEach((a) => S.selected.add(a.asset_id)); renderAssets(); };
document.getElementById("act-clear").onclick = () => { S.selected.clear(); document.getElementById("cb-all").checked = false; renderAssets(); };
function updateSel() {
  const n = S.selected.size;
  document.getElementById("sel-count").textContent = n ? `${n} selected` : "No assets selected";
  const b = document.getElementById("act-create"); b.disabled = !n; b.textContent = n ? `Review ${n} work order${n > 1 ? "s" : ""}` : "Review work orders";
  document.getElementById("act-clear").hidden = !n; renderContext(); renderSuggestions();
}
document.getElementById("act-create").onclick = async () => {
  try {
    const p = await post("/api/proposals", { scenario: S.scenario, asset_ids: [...S.selected], action: document.getElementById("act-type").value, assign_crews: document.getElementById("act-crews").checked });
    addBot({ reply: `Here is the plan for the **${S.selected.size} selected assets**. Review the impact and confirm.`, trace: ["Prepared from your selection"], proposal: p });
  } catch (e) { toast("Could not prepare work orders: " + e.message); }
};

// ── map + time slider ──────────────────────────────────────
function initMap() {
  S.map = L.map("map", { zoomControl: true, preferCanvas: true }).setView([45.9, -76.2], 6);
  L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}", { maxZoom: 16, attribution: "Esri, HERE, Garmin, OpenStreetMap contributors" }).addTo(S.map);
  L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Reference/MapServer/tile/{z}/{y}/{x}", { maxZoom: 16, pane: "overlayPane", opacity: 0.9 }).addTo(S.map);
  S.hazLayer = L.layerGroup().addTo(S.map); S.layer = L.layerGroup().addTo(S.map);
}
function assetState(a, t) {
  if (!a.onset) return "none";
  const on = new Date(a.onset).getTime(), en = new Date(a.end || a.onset).getTime() + 3.6e6;
  return t < on ? "upcoming" : t <= en ? "active" : "passed";
}
function renderMap(fit) {
  if (!S.layer) return;
  S.layer.clearLayers(); S.hazLayer.clearLayers();
  const rows = filtered(), t = S.t || Date.now();
  (S.timeline?.points || []).forEach((p) => {
    const pt = new Date(p.ts).getTime(); if (pt < t || pt >= t + 3.6e6 || p.lat == null) return;
    const wind = p.hazard === "Damaging wind";
    L.circle([p.lat, p.lon], { radius: 32000, weight: 1.5, color: wind ? "rgba(13,148,136,.8)" : "rgba(91,91,214,.85)", fillColor: wind ? "#0D9488" : "#5B5BD6", fillOpacity: 0.28 })
      .bindTooltip(`<b>${esc(p.place)}</b><br>${esc(p.hazard)} ${p.kind === "forecast" ? "forecast" : "observed"} at ${fmtT(p.ts)}`).addTo(S.hazLayer);
  });
  const order = { watch: 0, high: 1, very_high: 2 }, n = { active: 0, upcoming: 0, passed: 0 };
  rows.slice().sort((a, b) => order[a.tier] - order[b.tier]).forEach((a) => {
    if (a.lat == null) return;
    const st = assetState(a, t); if (n[st] != null) n[st]++;
    const crew = a.work_order && ["ASSIGNED", "IN_PROGRESS", "COMPLETED"].includes(a.work_order.status);
    let style = st === "active" ? { color: "#111", weight: 2, fillOpacity: 0.95, fillColor: TIER_COLOR[a.tier] }
              : st === "upcoming" ? { color: "#6B7280", weight: 1.5, dashArray: "3 3", fillOpacity: 0.4, fillColor: TIER_COLOR[a.tier] }
              : st === "passed" ? { color: "#fff", weight: 1, fillOpacity: 0.6, fillColor: "#C4C9D0" } : { color: "#fff", weight: 1, fillOpacity: 0.85, fillColor: TIER_COLOR[a.tier] };
    if (crew) style = { ...style, color: "#1F7A3E", weight: 3, dashArray: null };
    const m = L.circleMarker([a.lat, a.lon], { radius: 4 + Math.sqrt(Math.min(a.customers, 40000)) / 22, ...style });
    const when = st === "active" ? "Hazard in progress" : st === "upcoming" ? `Hazard starts ${fmtT(a.onset)}` : st === "passed" ? `Hazard ended ${fmtT(a.end)}` : "";
    m.bindTooltip(`<b>${esc(a.name)}</b><br>${TIER_LABEL[a.tier]} risk, ${Math.round(a.p * 100)}%${when ? " · " + when : ""}<br>${fmtN(a.customers)} customers${crew ? `<br>Crew ${esc(a.work_order.crew || "")} assigned` : ""}`);
    m.on("click", () => openAsset(a.asset_id)); m.addTo(S.layer);
  });
  document.getElementById("tl-stat").textContent = `${n.active} under hazard · ${n.upcoming} upcoming · ${n.passed} passed`;
  if (fit || !S._fitted) { const pts = rows.filter((a) => a.lat != null).map((a) => [a.lat, a.lon]); if (pts.length) { S.map.fitBounds(pts, { padding: [60, 30], maxZoom: 9 }); S._fitted = true; } }
}
function setupTimeline() {
  const tl = S.timeline, r = document.getElementById("tl-range"); stopPlay();
  S.t0 = new Date(tl.start).getTime(); S.t1 = new Date(tl.end).getTime();
  const steps = Math.max(1, Math.round((S.t1 - S.t0) / 3.6e6)); r.max = steps;
  const idx = S.kind === "live" ? Math.min(steps, Math.max(0, Math.round((Date.now() - S.t0) / 3.6e6))) : 0;
  r.value = idx; setTime(idx, false);
  document.getElementById("tl-start").textContent = fmtDT(tl.start); document.getElementById("tl-end").textContent = fmtDT(tl.end);
}
function setTime(idx, redraw = true) {
  S.t = S.t0 + idx * 3.6e6;
  const d = new Date(S.t), r_ = S.kind === "live" ? rel(hoursBetween(new Date(), d)) : "";
  document.getElementById("tl-time").textContent = fmtDT(d.toISOString());
  document.getElementById("tl-kind").textContent = (S.kind === "live" ? "forecast" : "observed weather") + (r_ ? ` · ${r_}` : "");
  if (redraw) renderMap();
}
document.getElementById("tl-range").addEventListener("input", (e) => setTime(+e.target.value));
document.getElementById("tl-reset").addEventListener("click", () => { setupTimeline(); renderMap(); });
document.getElementById("tl-play").addEventListener("click", () => (S.timer ? stopPlay() : startPlay()));
function startPlay() { const r = document.getElementById("tl-range"); if (+r.value >= +r.max) r.value = 0; document.getElementById("tl-play").textContent = "Pause";
  S.timer = setInterval(() => { if (+r.value >= +r.max) return stopPlay(); r.value = +r.value + 1; setTime(+r.value); }, 650); }
function stopPlay() { clearInterval(S.timer); S.timer = null; const b = document.getElementById("tl-play"); if (b) b.textContent = "Play"; }

// ── assistant ──────────────────────────────────────────────
function renderContext() {
  const c = [`<span class="ctx">${S.kind === "live" ? "Live forecast" : "Training replay"}</span>`];
  if (S.depot) c.push(`<span class="ctx">Depot ${S.depot}</span>`);
  if (S.selected.size) c.push(`<span class="ctx sel">${S.selected.size} selected assets included</span>`);
  document.getElementById("as-context").innerHTML = c.join("");
}
function renderSuggestions() {
  if (!S.overview) return;
  const o = S.overview, c = o.outside_crews, sug = [];
  const scope = S.depot ? ` at ${S.depot}` : "";
  const avail = filtered().filter((a) => !a.work_order);
  const overdue = avail.filter((a) => a.days_since_trim > 1095).length;
  const approved = S.orders.filter((w) => w.status === "APPROVED" && !w.crew).length;
  if (S.selected.size) sug.push(`Create orders and assign crews for the ${S.selected.size} selected assets`);
  if (c.state === "too_late" && c.shortfall) sug.push(`Cover the ${c.shortfall}-crew gap with the nearest spare local line crews`);
  if (c.state === "request") sug.push(`Draft the outside crew request: how many, for which depots, by when`);
  if (avail.length) sug.push(`Position crews now at the 10 feeders${scope} with the most customers at risk`);
  if (overdue) sug.push(`Clear vegetation on the ${Math.min(overdue, 10)} overdue high-risk feeders${scope}`);
  if (approved) sug.push(`Assign crews to the ${approved} approved work orders`);
  sug.push(S.kind === "live" ? "Which depots are short of crews, and by how much?" : "How did the model do on past storms?");
  document.getElementById("suggest").innerHTML = sug.slice(0, 5).map((s) => `<button type="button">${esc(s)}</button>`).join("");
  document.querySelectorAll("#suggest button").forEach((b) => (b.onclick = () => send(b.textContent)));
}
function greet() {
  const o = S.overview, e = o.event, r = S.readiness;
  const text = e.assets_at_risk
    ? `**${esc(e.hazard || "Hazard")}** reaches the first asset ${e.onset ? `**${fmtDT(e.onset)}** (${rel(hrsTo(e.onset))})` : ""}. **${fmtN(e.assets_at_risk)} assets** are at high or very high risk, with ${fmtN(e.customers_on_at_risk_feeders)} customers on at-risk feeders. Readiness is **${r.coverage_pct}%**.\n\nTell me what to do, or pick a suggestion below. I will draft the work orders and you confirm.`
    : "No damaging weather reaches LGC assets in this window. Ask me anything about the forecast, past storms or the crews.";
  addBot({ reply: text, trace: [] });
}
function addUser(text) { const el = document.createElement("div"); el.className = "msg user"; el.textContent = text; document.getElementById("thread").appendChild(el); scrollThread(); }
function addThinking() { const el = document.createElement("div"); el.className = "msg bot thinking"; el.textContent = "Working on it…"; document.getElementById("thread").appendChild(el); scrollThread(); return el; }
function scrollThread() { const t = document.getElementById("thread"); t.scrollTop = t.scrollHeight; }
function addBot(r) {
  const el = document.createElement("div"); el.className = "msg bot";
  let html = r.trace && r.trace.length ? `<div class="trace">${r.trace.map(esc).join(" · ")}</div>` : "";
  html += `<div class="body">${md(r.reply)}</div>`;
  (r.tables || []).forEach((t) => {
    if (t.kind === "assets" && t.rows.length) html += `<details class="tbl"><summary>${esc(t.title)} (${t.rows.length})</summary><div class="tablewrap"><table class="grid"><thead><tr><th>Asset</th><th>Depot</th><th>Chance</th><th>Starts</th><th class="r">Customers</th></tr></thead><tbody>${
      t.rows.map((a) => `<tr><td>${esc(a.name)}</td><td>${a.depot_id}</td><td>${Math.round(a.outage_chance * 100)}%</td><td>${fmtT(a.onset)}</td><td class="r">${fmtN(a.customers)}</td></tr>`).join("")}</tbody></table></div></details>`;
    if (t.kind === "genie" && t.columns.length) html += `<details class="tbl"><summary>${esc(t.title)} (${t.rows.length} rows)</summary><div class="tablewrap"><table class="grid"><thead><tr>${t.columns.map((c) => `<th>${esc(c)}</th>`).join("")}</tr></thead><tbody>${
      t.rows.map((row) => `<tr>${row.map((v) => `<td>${esc(v)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>${t.sql ? `<pre>${esc(t.sql)}</pre>` : ""}</details>`;
  });
  el.innerHTML = html;
  if (r.proposal) el.appendChild(proposalCard(r.proposal));
  document.getElementById("thread").appendChild(el); scrollThread();
}
async function send(text) {
  text = (text || "").trim(); if (!text || S.busy) return;
  S.busy = true; document.getElementById("send").disabled = true; addUser(text);
  const th = addThinking();
  try {
    const r = await post("/api/assistant", { scenario: S.scenario, message: text, history: S.history, selected_asset_ids: [...S.selected] });
    th.remove(); addBot(r);
    S.history.push({ role: "user", content: text }, { role: "assistant", content: r.reply + (r.proposal ? ` [proposal ${r.proposal.proposal_id} awaiting confirmation]` : "") });
  } catch (e) { th.remove(); addBot({ reply: `I could not complete that: ${esc(e.message)}`, trace: [] }); }
  S.busy = false; document.getElementById("send").disabled = false;
}
document.getElementById("composer").addEventListener("submit", (e) => { e.preventDefault(); const m = document.getElementById("msg"); send(m.value); m.value = ""; });
document.getElementById("msg").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); document.getElementById("composer").requestSubmit(); } });

// ── proposal card (single confirm path for assistant, list, drawer and work orders) ──
function proposalCard(p) {
  const card = document.createElement("div"); card.className = "card";
  const r = S.readiness, tot = Math.max(1, r.exposure_total_customer_hours), im = p.impact;
  let body;
  if (p.kind === "CREATE_WORK_ORDERS") {
    const eh = p.items.reduce((s, i) => s + (i.eh || 0), 0);
    const short = (im.capacity || []).filter((c) => c.short > 0);
    body = `<h4>${esc(p.action_label)} · ${p.items.length} asset${p.items.length > 1 ? "s" : ""}</h4><div class="pid">Proposal ${p.proposal_id} · not yet created</div>
      <div class="impact"><div>Customers covered<b>${fmtN(im.customers)}</b></div><div>Customer-hours at stake<b>${fmtN(im.expected_customer_hours)}</b></div>
        <div>Customer-hours avoided (est.)<b>${fmtN(im.customer_hours_protected)}</b></div><div>Value to customers (est.)<b>${fmtC(im.cost_avoided_cad)}</b></div></div>
      ${im.crews_planned != null ? `<div class="delta">Crews planned <b>${im.crews_planned} of ${p.items.length}</b> · ${im.crews_arrive_before_onset} arrive before the hazard · ${im.crews_borrowed} from other depots${im.without_free_crew ? ` · <span class="late">${im.without_free_crew} without a free crew</span>` : ""}</div>` : ""}
      <div class="delta">${im.crews_planned != null ? "On confirm, crew coverage" : "Once crews are assigned, crew coverage"} rises by up to <b>+${(100 * im.expected_customer_hours / tot).toFixed(1)} pts</b>. First hazard ${fmtT(im.earliest_onset)}.</div>
      ${short.length && im.crews_planned == null ? `<div class="warnl">Not enough free ${esc(im.crew_type.toLowerCase())} crews: ${short.map((c) => `${c.depot_id} needs ${c.orders}, has ${c[`free_${im.crew_type.toLowerCase()}_crews`]}`).join("; ")}. Assign from other depots after approval.</div>` : ""}
      ${(im.cannot_reach_before_onset || []).length ? `<div class="warnl">${im.cannot_reach_before_onset.length} cannot be reached before the hazard starts.</div>` : ""}
      ${(p.skipped_existing || []).length ? `<div class="muted">${p.skipped_existing.length} skipped: already have an open order of this type.</div>` : ""}
      <details><summary class="muted">Assets</summary><ul class="items">${p.items.map((i) => `<li>${esc(i.name)} · ${i.depot_id} · ${Math.round(i.outage_chance * 100)}% · ${fmtN(i.customers)} customers${i.crew ? ` · crew ${i.crew.crew_id}${i.crew.from_other_depot ? ` from ${i.crew.crew_depot}` : ""}, ${fmtDur(i.crew.drive_h)}` : ""}</li>`).join("")}</ul></details>
      <div class="muted" style="margin-top:6px">Estimate: ${Math.round((im.effectiveness_assumed || 0) * 100)}% of customer-hours at stake avoided for this action, valued at C$4.20 per kWh.</div>`;
  } else {
    body = `<h4>Assign crews · ${p.pairs.length} work order${p.pairs.length > 1 ? "s" : ""}</h4><div class="pid">Proposal ${p.proposal_id} · not yet applied</div>
      <div class="impact"><div>Arrive before hazard<b>${im.arrive_before_onset} of ${p.pairs.length}</b></div><div>Borrowed from other depots<b>${im.borrowed_from_other_depots}</b></div>
        <div>Customer-hours avoided (est.)<b>${fmtN(im.customer_hours_protected)}</b></div><div>Value to customers (est.)<b>${fmtC(im.cost_avoided_cad)}</b></div></div>
      ${(im.unassigned_no_free_crew || []).length ? `<div class="warnl">${im.unassigned_no_free_crew.length} order(s) have no free crew of the right type.</div>` : ""}
      <details><summary class="muted">Assignments</summary><ul class="items">${p.pairs.map((x) => `<li>${esc(x.asset)}: ${x.crew_id}${x.from_other_depot ? ` (from ${x.crew_depot})` : ""} · drive ${fmtDur(x.drive_h)} · ${x.arrives_before_onset ? '<span class="good">before hazard</span>' : '<span class="late">after hazard starts</span>'}</li>`).join("")}</ul></details>`;
  }
  card.innerHTML = body + `<div class="actions"><button class="primary small" data-a="ok">${p.kind === "CREATE_WORK_ORDERS" ? `Create ${p.items.length} work order${p.items.length > 1 ? "s" : ""}${p.impact.crews_planned ? ` and assign ${p.impact.crews_planned} crew${p.impact.crews_planned > 1 ? "s" : ""}` : ""}` : `Assign ${p.pairs.length} crew${p.pairs.length > 1 ? "s" : ""}`}</button><button class="ghost-dark small" data-a="no">Discard</button></div>`;
  card.querySelector('[data-a="ok"]').onclick = async (ev) => {
    ev.target.disabled = true;
    try {
      const r2 = await post(`/api/proposals/${p.proposal_id}/confirm`);
      const b = r2.readiness_before, a = r2.readiness_after, res = r2.result;
      card.classList.add("done");
      card.querySelector(".pid").textContent = `Proposal ${p.proposal_id} · confirmed ${fmtT(new Date().toISOString())}`;
      const parts = []; if (res.created.length) parts.push(`${res.created.length} work orders created`); if (res.assigned.length) parts.push(`${res.assigned.length} crews assigned`);
      card.querySelector(".actions").outerHTML = `<div class="delta">Confirmed. ${parts.join(", ") || "Nothing changed"}${res.skipped.length ? `, ${res.skipped.length} skipped` : ""}${(res.crew_conflicts || []).length ? `, ${res.crew_conflicts.length} crews taken meanwhile` : ""}.
        Crew coverage <b>${b.coverage_pct}% → ${a.coverage_pct}%</b> · customers readied ${fmtN(b.customers_ready)} → <b>${fmtN(a.customers_ready)}</b> · customer-hours avoided (est.) ${fmtN(b.est_outage_hours_avoided)} → <b>${fmtN(a.est_outage_hours_avoided)}</b></div>`;
      S.selected.clear(); S.history.push({ role: "assistant", content: `[proposal ${p.proposal_id} confirmed by the user: ${JSON.stringify(res)}]` });
      await refreshData({ bump: true });
    } catch (e) { ev.target.disabled = false; toast("Could not confirm: " + e.message); }
  };
  card.querySelector('[data-a="no"]').onclick = async () => {
    try { await post(`/api/proposals/${p.proposal_id}/discard`); card.classList.add("gone"); card.querySelector(".pid").textContent = `Proposal ${p.proposal_id} · discarded`; card.querySelector(".actions").outerHTML = `<div class="muted">Discarded. Nothing was created.</div>`; }
    catch (e) { toast("Could not discard: " + e.message); }
  };
  return card;
}

// ── drawer ─────────────────────────────────────────────────
async function openAsset(id) {
  const d = document.getElementById("drawer"), inner = document.getElementById("drawer-inner");
  d.classList.add("open"); d.setAttribute("aria-hidden", "false"); inner.innerHTML = `<div class="spinner">Loading asset…</div>`;
  const a = await api(`/api/asset?scenario=${S.scenario}&asset_id=${encodeURIComponent(id)}`);
  const maxC = Math.max(0.001, ...a.drivers.map((x) => x.contribution || 0));
  const q = (code) => `<button data-a="${code}"><b>${ACTION_LABEL[code]}</b><span>protects ~${fmtN(a.protects_by_action[code])} cust-h</span></button>`;
  inner.innerHTML = `
    <div class="d-head"><div><h2>${esc(a.name)}</h2><div class="sub">${esc(a.type)} · ${a.asset_id} · ${esc(a.region || "")}</div></div><button class="close" aria-label="Close" onclick="closeDrawer()">×</button></div>
    <div style="margin-top:10px"><span class="pill ${a.tier}">${TIER_LABEL[a.tier]} risk</span> <b style="margin-left:6px">${Math.round(a.p * 100)}%</b> <span class="muted">chance of outage · exposure ${fmtN(a.expected_customer_hours)} customer-hours</span></div>
    <div class="quick">${q("PRE_STAGE_CREW")}${q("VEGETATION_CLEAR")}${q("PATROL")}${q("PROTECT_ASSET")}</div>
    <div class="d-sec"><h4>Timing</h4>${timelineSvg(a)}
      <dl class="kv"><dt>Hazard starts</dt><dd>${fmtDT(a.onset)} <span class="muted">${rel(hrsTo(a.onset))}</span></dd><dt>Peak</dt><dd>${fmtDT(a.peak)}</dd><dt>Ends</dt><dd>${fmtDT(a.end)}</dd>
        <dt>Drive from depot</dt><dd>${fmtDur(a.drive_h)} from ${esc(a.depot_town || a.depot_id)} (${a.depot_id})</dd><dt>Typical restoration</dt><dd>${fmtDur(a.expected_restoration_h)} if it fails</dd></dl></div>
    <div class="d-sec"><h4>What drives the outage chance</h4><div class="muted" style="margin-bottom:6px">Percentage points each hazard adds.</div>
      ${a.drivers.map((x) => `<div class="drv"><span>${x.hazard}</span><div class="bar"><i style="width:${Math.round(((x.contribution || 0) / maxC) * 100)}%"></i></div><span class="r muted">+${Math.round((x.contribution || 0) * 100)}</span></div>`).join("")}
      <dl class="kv" style="margin-top:8px"><dt>Freezing rain</dt><dd>${a.freezing_rain_h ?? 0} h</dd><dt>Max gust</dt><dd>${a.gust_kmh ?? "–"} km/h</dd><dt>River level</dt><dd>${a.river_percentile != null ? Math.round(a.river_percentile * 100) + "th percentile" : "–"}</dd></dl></div>
    <div class="d-sec"><h4>Asset</h4><dl class="kv"><dt>Customers</dt><dd>${fmtN(a.customers)}</dd><dt>Critical facilities</dt><dd>${a.critical_facilities}</dd><dt>Voltage</dt><dd>${a.voltage_kv ? a.voltage_kv + " kV" : "–"}</dd>
      <dt>Last vegetation trim</dt><dd>${a.days_since_trim != null ? fmtN(a.days_since_trim) + " days ago" + (a.days_since_trim > 1095 ? ' <span class="tag short">Overdue</span>' : "") : "–"}</dd></dl></div>
    <div class="d-sec"><h4>Work orders and history</h4>
      ${a.work_orders.length ? `<table class="grid"><tbody>${a.work_orders.map((w) => `<tr><td>${w.id}</td><td>${esc(w.action)}</td><td><span class="st ${w.status}">${STATUS_LABEL[w.status]}</span></td><td class="muted">${w.crew || ""}</td></tr>`).join("")}</tbody></table>` : `<div class="muted">No work orders yet.</div>`}
      ${a.history.length ? `<ul class="items" style="margin-top:8px">${a.history.map((h) => `<li class="muted">${fmtDT(h.at)} · ${esc(h.event.replace("STATUS_", "").toLowerCase())} · ${esc(h.actor)}</li>`).join("")}</ul>` : ""}</div>`;
  inner.querySelectorAll(".quick button").forEach((b) => b.addEventListener("click", async () => {
    try {
      const p = await post("/api/proposals", { scenario: S.scenario, asset_ids: [a.asset_id], action: b.dataset.a, assign_crews: true });
      addBot({ reply: `Plan for **${esc(a.name)}**. Confirm to create it.`, trace: ["Prepared from the asset panel"], proposal: p }); closeDrawer();
    } catch (e) { toast(e.message); }
  }));
}
function closeDrawer() { const d = document.getElementById("drawer"); d.classList.remove("open"); d.setAttribute("aria-hidden", "true"); }
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeDrawer(); });
function timelineSvg(a) {
  if (!a.onset || !a.as_of) return "";
  const t0 = S.kind === "live" ? Date.now() : new Date(a.as_of).getTime(), on = new Date(a.onset).getTime(), en = new Date(a.end || a.onset).getTime() + 3.6e6;
  const arrive = t0 + (a.drive_h || 0) * 3.6e6, lo = Math.min(t0, on) - 3.6e6, hi = Math.max(en, arrive) + 3.6e6, x = (t) => 10 + ((t - lo) / (hi - lo)) * 380;
  return `<svg class="tl" viewBox="0 0 400 60" role="img" aria-label="Timeline"><rect x="${x(t0)}" y="10" width="${Math.max(2, x(arrive) - x(t0))}" height="11" rx="3" fill="#1F7A3E"/>
    <text x="${x(t0)}" y="8" font-size="10" fill="#4B5563">Crew drive if sent now</text><rect x="${x(on)}" y="30" width="${Math.max(2, x(en) - x(on))}" height="11" rx="3" fill="#0B5CAD"/>
    <text x="${x(on)}" y="55" font-size="10" fill="#4B5563">Hazard ${fmtT(a.onset)} to ${fmtT(a.end)}</text><line x1="${x(t0)}" x2="${x(t0)}" y1="4" y2="46" stroke="#111" stroke-dasharray="3 3"/></svg>`;
}

// ── work orders ────────────────────────────────────────────
async function loadOrders() {
  const r = await api(`/api/workorders?scenario=${S.scenario}`); S.orders = r.items;
  document.getElementById("c-orders").textContent = S.orders.filter((w) => !["COMPLETED", "CANCELLED"].includes(w.status)).length || "";
  document.getElementById("wo-export").href = `/api/workorders/handover.csv?scenario=${S.scenario}`;
  renderOrders(); renderSuggestions();
}
function renderOrders() {
  const tb = document.querySelector("#wo-table tbody"), dsel = document.getElementById("wo-depot"), ssel = document.getElementById("wo-status");
  const deps = [...new Set(S.orders.map((w) => w.depot_id))].sort(), keep = dsel.value;
  dsel.innerHTML = `<option value="">All depots</option>` + deps.map((d) => `<option ${d === keep ? "selected" : ""}>${d}</option>`).join("");
  dsel.onchange = ssel.onchange = renderOrders;
  const items = S.orders.filter((w) => (!dsel.value || w.depot_id === dsel.value) && (ssel.value === "" || (ssel.value === "open" ? !["COMPLETED", "CANCELLED"].includes(w.status) : w.status === ssel.value)));
  const vis = new Set(items.map((w) => w.id)); [...S.woSelected].forEach((id) => { if (!vis.has(id)) S.woSelected.delete(id); });
  document.getElementById("wo-sel").textContent = `${S.woSelected.size} selected`;
  if (!items.length) { tb.innerHTML = `<tr><td colspan="11" class="empty">No work orders here yet. Ask the assistant, or select assets in Priority assets.</td></tr>`; return; }
  const now = Date.now();
  tb.innerHTML = items.map((w) => {
    const toAssign = (w.source || "").includes("training") ? "n/a" : w.assigned_at ? fmtDur(hoursBetween(w.created_at, w.assigned_at)) : (["COMPLETED", "CANCELLED"].includes(w.status) ? "–" : `waiting ${fmtDur((now - new Date(w.created_at)) / 3.6e6)}`);
    const src = (w.source || "").startsWith("assistant") ? `<span class="tag ai">Assistant</span>` : "";
    const train = (w.source || "").includes("training") ? ` <span class="tag train">Training</span>` : "";
    const next = w.next_status ? `<div class="wo-upd">${w.next_status === "ASSIGNED" ? `<select class="crew" aria-label="Crew"><option value="">Choose crew…</option></select>` : ""}
      <button class="primary small go">${NEXT_VERB[w.next_status] || w.next_status}</button>${w.status === "ASSIGNED" ? `<button class="ghost-dark small unassign">Unassign</button>` : ""}
      <button class="danger cancel">Cancel</button><input class="reason" placeholder="Reason" hidden style="width:120px;padding:3px 6px"></div>` : "";
    return `<tr data-id="${w.id}" data-depot="${w.depot_id}" data-next="${w.next_status || ""}" data-ctype="${w.crew_type}">
      <td class="cb"><input type="checkbox" ${S.woSelected.has(w.id) ? "checked" : ""} ${w.status !== "APPROVED" || w.crew ? "disabled" : ""} aria-label="Select ${w.id}"></td>
      <td>${w.id}<div class="asset-id">${src}${train}</div></td><td><div class="asset-nm">${esc(w.asset)}</div><div class="asset-id">${w.asset_id} · ${w.depot_id}</div></td>
      <td>${esc(w.action)}</td><td><span class="st ${w.status}">${STATUS_LABEL[w.status]}</span></td><td>${w.crew || '<span class="muted">–</span>'}</td>
      <td>${w.onset ? `${fmtT(w.onset)} <span class="muted">${rel(hrsTo(w.onset))}</span>` : "–"}</td>
      <td>${fmtDT(w.created_at)}<div class="asset-id">${esc(w.created_by)}</div></td><td>${toAssign}</td><td class="r">${fmtN(w.protects_ch)}</td><td>${next}</td></tr>`;
  }).join("");
  tb.querySelectorAll("tr[data-id]").forEach((tr) => {
    const cb = tr.querySelector("input[type=checkbox]");
    cb.onclick = (e) => { e.stopPropagation(); cb.checked ? S.woSelected.add(tr.dataset.id) : S.woSelected.delete(tr.dataset.id); document.getElementById("wo-sel").textContent = `${S.woSelected.size} selected`; };
    const crewSel = tr.querySelector(".crew");
    if (crewSel) crewSel.onfocus = async () => {
      if (crewSel.options.length > 1) return;
      const cs = await api(`/api/crews/for_order?scenario=${S.scenario}&work_order_id=${tr.dataset.id}`);
      crewSel.innerHTML = `<option value="">Choose crew…</option>` + cs.map((c) => `<option value="${c.crew_id}" ${c.busy ? "disabled" : ""}>${c.crew_id} · ${fmtDur(c.drive_h)}${c.own_depot ? "" : " · " + esc(c.town)}${c.busy ? " (busy)" : ""}</option>`).join("");
    };
    const go = tr.querySelector(".go");
    if (go) go.onclick = async (e) => {
      e.stopPropagation();
      const nxt = tr.dataset.next, crew = crewSel ? crewSel.value : null;
      if (nxt === "ASSIGNED" && !crew) { toast("Choose a crew first, or use Review crew assignments for suggestions."); return; }
      try { await post(`/api/workorders/${tr.dataset.id}/status`, { status: nxt, crew_id: crew }); toast(`${tr.dataset.id}: ${STATUS_LABEL[nxt]}`); await refreshData({ bump: true }); }
      catch (err) { toast(err.message); }
    };
    const cancel = tr.querySelector(".cancel"), rin = tr.querySelector(".reason");
    if (cancel) cancel.onclick = async (e) => {
      e.stopPropagation();
      if (rin.hidden) { rin.hidden = false; rin.focus(); cancel.textContent = "Confirm cancel"; return; }
      if (!rin.value.trim()) { toast("Enter a reason to cancel."); rin.focus(); return; }
      try { await post(`/api/workorders/${tr.dataset.id}/status`, { status: "CANCELLED", reason: rin.value.trim() }); toast(`${tr.dataset.id} cancelled`); await refreshData(); } catch (err) { toast(err.message); }
    };
    const un = tr.querySelector(".unassign");
    if (un) un.onclick = async (e) => { e.stopPropagation();
      try { await post(`/api/workorders/${tr.dataset.id}/status`, { status: "UNASSIGN", reason: "released by planner" }); toast(`${tr.dataset.id}: crew released`); await refreshData(); } catch (err) { toast(err.message); } };
  });
}
document.getElementById("wo-all").addEventListener("change", (e) => {
  S.orders.filter((w) => w.status === "APPROVED" && !w.crew).forEach((w) => (e.target.checked ? S.woSelected.add(w.id) : S.woSelected.delete(w.id))); renderOrders(); });
document.getElementById("wo-assign").onclick = async () => {
  try {
    const p = await post("/api/proposals/assign", { scenario: S.scenario, work_order_ids: S.woSelected.size ? [...S.woSelected] : null, depot_id: document.getElementById("wo-depot").value || null });
    addBot({ reply: `Suggested crews for **${p.pairs.length} approved orders**, matching crew type and preferring the asset's own depot, then the nearest free crew.`, trace: ["Prepared from the work order list"], proposal: p });
  } catch (e) { toast(e.message); }
};

// ── tabs: briefing, model ──────────────────────────────────
document.querySelectorAll("#tabs button").forEach((b) => b.addEventListener("click", () => {
  S.tab = b.dataset.t; document.querySelectorAll("#tabs button").forEach((x) => x.classList.toggle("active", x === b));
  document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t.id === `tab-${S.tab}`));
  if (S.tab === "brief") loadBriefs(); if (S.tab === "model") loadModel(); if (S.tab === "orders") renderOrders();
}));
async function loadBriefs() {
  const list = document.getElementById("brief-list"), body = document.getElementById("brief-body");
  list.innerHTML = `<div class="spinner">Loading…</div>`; body.innerHTML = "";
  try { S.briefs = await api(`/api/briefs?scenario=${S.scenario}`); } catch (e) { list.innerHTML = `<div class="empty">Could not load briefings. <button class="link" onclick="loadBriefs()">Retry</button></div>`; return; }
  if (!S.briefs.length) { list.innerHTML = `<div class="empty">No briefings for this scenario yet.</div>`; return; }
  list.innerHTML = S.briefs.map((b, i) => `<div class="it" data-i="${i}" role="button" tabindex="0"><span>${esc(b.region)}</span><span class="muted">${b.at_risk}</span></div>`).join("");
  list.querySelectorAll(".it").forEach((el) => { el.onclick = () => openBrief(+el.dataset.i); el.onkeydown = (e) => { if (e.key === "Enter") openBrief(+el.dataset.i); }; });
  openBrief(0);
}
function openBrief(i) {
  document.querySelectorAll("#brief-list .it").forEach((el) => el.classList.toggle("sel", +el.dataset.i === i));
  const b = S.briefs[i];
  document.getElementById("brief-body").innerHTML = `<h3>${esc(b.region)}</h3>
    <div class="facts"><span>Hazard in this region <b>${fmtDT(b.onset)}</b> to <b>${fmtDT(b.end)}</b></span><span>Assets at risk <b>${b.at_risk}</b></span><span>Customers <b>${fmtN(b.customers)}</b></span><span>Outside-crew deadline <b>${fmtDT(b.decide_by)}</b></span></div>
    <div class="muted"><span class="tag ai">AI-generated</span> Written ${fmtDT(b.generated_at)} from this region's scored data. The facts above come straight from the data; if the text disagrees, the facts are correct.</div>
    ${md(b.brief_md)}
    <button class="ghost-dark small" id="brief-act">Turn this briefing into work orders</button>`;
  document.getElementById("brief-act").onclick = () => send(`Create the work orders recommended in the shift briefing for ${b.region}`);
}
async function loadModel() {
  const tb = document.querySelector("#model-table tbody"); tb.innerHTML = `<tr><td colspan="5" class="spinner">Loading…</td></tr>`;
  try { const r = await api("/api/model"); const pct = (v) => `${Math.round(parseFloat(v) * 100)}%`;
    tb.innerHTML = r.map((x) => `<tr><td>${esc(x.event)}</td><td>${x.event_date}</td><td class="r">${fmtN(x.assets_failed)}</td><td class="r">${pct(x.model_top10pct_recall)}</td><td class="r">${pct(x.baseline_top10pct_recall)}</td></tr>`).join("");
  } catch (e) { tb.innerHTML = `<tr><td colspan="5" class="empty">${esc(e.message)}</td></tr>`; }
}

document.getElementById("train-reset").onclick = async () => {
  if (S.kind === "live") return;
  try { const r = await post(`/api/training/reset?scenario=${S.scenario}`); toast(`Exercise reset: ${r.work_orders_removed} training orders removed`); await loadScenario(S.scenario); }
  catch (e) { toast(e.message); }
};

init().catch((e) => { document.getElementById("event").innerHTML = `<span class="late">Could not load data: ${esc(e.message)}</span>`; });
