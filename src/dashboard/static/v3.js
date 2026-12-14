"use strict";

const $ = (id) => document.getElementById(id);
let currentSymbol = null;

async function api(path, opts) {
  const res = await fetch(path, opts);
  if (!res.ok) throw new Error(`${res.status} ${await res.text()}`);
  return res.json();
}

function badge(text, cls) {
  const span = document.createElement("span");
  span.className = "badge " + (cls || "neutral");
  span.textContent = text;
  return span;
}

function macroClass(macro) {
  if (macro === "TREND_UP") return "bull";
  if (macro === "TREND_DOWN") return "bear";
  if (macro === "RANGE") return "warn";
  return "neutral";
}

function microClass(micro) {
  if (!micro) return "neutral";
  if (micro.startsWith("LONG")) return "bull";
  if (micro.startsWith("SHORT")) return "bear";
  return "neutral";
}

async function loadSymbols() {
  const data = await api("/api/v3/symbols");
  const sel = $("symbol");
  sel.innerHTML = "";
  for (const s of data.symbols) {
    const opt = document.createElement("option");
    opt.value = s;
    opt.textContent = s;
    sel.appendChild(opt);
  }
  if (data.symbols.length) currentSymbol = data.symbols[0];
  sel.onchange = () => { currentSymbol = sel.value; refresh(); };
  await refresh();
}

async function refresh() {
  if (!currentSymbol) { $("status").textContent = "no symbols"; return; }
  try {
    renderOverview(await api(`/api/v3/overview/${currentSymbol}`));
    $("status").textContent = "updated " + new Date().toLocaleTimeString();
  } catch (err) {
    $("status").textContent = "error: " + err.message;
  }
}

function renderOverview(data) {
  const decision = data.decision || {};
  renderTiles(data.symbol, decision);
  renderMarket(data.symbol, decision);
  renderRead(decision.read || {});
  renderStrategies(decision.actions || []);
  renderChosen(decision.chosen);
  renderEvidence(data.audit, data.evolution);
  renderConfig(data.config || {});
  loadHistory();
  loadAudits();
}

async function loadAudits() {
  if (!currentSymbol) return;
  try {
    const data = await api(`/api/v3/audits/${currentSymbol}?limit=10`);
    renderAudits(data.audits || []);
  } catch (e) { /* ignore */ }
}

function renderAudits(audits) {
  const host = $("audits-table");
  $("audits-meta").textContent = audits.length + " audits";
  if (!audits.length) { host.textContent = "no audits yet"; return; }
  const rows = audits.map((a) => {
    const vp = (a.by_strategy || {}).vp_structure || {};
    const vf = (a.by_strategy || {}).value_fade || {};
    return `<tr><td>${a.run_id}</td><td class="muted">${a.read_source || ""}</td>` +
           `<td class="num">${vp.fills ?? 0}</td><td class="num">${vp.total_r ?? "—"}</td>` +
           `<td class="num">${vf.fills ?? 0}</td><td class="num">${vf.total_r ?? "—"}</td></tr>`;
  }).join("");
  host.innerHTML = `<table class="table"><thead><tr><th>audit</th><th>read</th>` +
    `<th class="num">vp fills</th><th class="num">vp R</th>` +
    `<th class="num">vf fills</th><th class="num">vf R</th></tr></thead><tbody>${rows}</tbody></table>`;
}

async function loadHistory() {
  if (!currentSymbol) return;
  try {
    const data = await api(`/api/v3/history/${currentSymbol}?limit=25`);
    renderHistory(data.runs || []);
  } catch (e) { /* ignore */ }
}

function renderHistory(runs) {
  const host = $("history-table");
  $("history-meta").textContent = runs.length + " runs";
  if (!runs.length) { host.textContent = "no runs yet"; return; }
  const rows = runs.map((r) => {
    const ch = r.chosen;
    const chosen = ch ? `${ch.strategy} ${ch.direction} ${ch.kind} rr=${ch.rr}` : "HOLD";
    const conf = r.confidence ? ` <span class="badge gold">${r.confidence}</span>` : "";
    return `<tr><td>${r.run_id}</td><td class="muted">${r.macro} / ${r.micro}${conf}</td>` +
           `<td>${chosen}</td></tr>`;
  }).join("");
  host.innerHTML = `<table class="table"><thead><tr><th>run</th><th>read</th><th>chosen</th></tr></thead>` +
    `<tbody>${rows}</tbody></table>`;
}

function renderTiles(symbol, decision) {
  const price = decision.price || {};
  const read = decision.read || {};
  const chosen = decision.chosen;
  $("t-price").textContent = price.micro_close ?? "—";
  $("t-price-meta").textContent = `macro ${price.macro_close ?? "—"} · ${symbol}`;
  $("t-read").textContent = read.macro || "—";
  $("t-read").className = "value " + (read.macro === "TREND_UP" ? "ok" : read.macro === "TREND_DOWN" ? "bad" : "warn");
  $("t-read-meta").textContent = `micro ${read.micro || "—"}${read.macro_confidence ? " · conf " + read.macro_confidence : ""}`;
  $("t-decision").textContent = chosen ? `${chosen.direction}` : "HOLD";
  $("t-decision").className = "value " + (chosen ? (chosen.direction === "LONG" ? "ok" : "bad") : "");
  $("t-decision-meta").textContent = chosen ? `${chosen.strategy_id} · rr ${chosen.order.rr}` : "no order";
  $("t-run").textContent = decision._run_id || "—";
  $("t-run-meta").textContent = decision.generated_at || "";
}

function renderMarket(symbol, decision) {
  const host = $("market-shots");
  host.innerHTML = "";
  const runId = decision._run_id;
  if (!runId) { host.textContent = "no run yet"; return; }
  for (const which of ["macro", "micro"]) {
    const fig = document.createElement("figure");
    fig.style.margin = "0";
    const img = document.createElement("img");
    img.className = "kline-img";
    img.src = `/api/v3/snapshot/${symbol}/${runId}/${which}`;
    img.alt = which;
    const cap = document.createElement("figcaption");
    cap.className = "muted";
    cap.style.fontSize = "11px";
    cap.textContent = which;
    fig.appendChild(img); fig.appendChild(cap);
    host.appendChild(fig);
  }
}

function renderRead(read) {
  const host = $("read-badges");
  host.innerHTML = "";
  host.appendChild(badge(`macro ${read.macro || "—"}`, macroClass(read.macro)));
  host.appendChild(badge(`micro ${read.micro || "—"}`, microClass(read.micro)));
  if (read.macro_confidence) host.appendChild(badge(`conf ${read.macro_confidence}`, "gold"));
  $("read-reasoning").textContent = read.reasoning || "—";
}

function renderStrategies(actions) {
  const host = $("strategies-table");
  if (!actions.length) { host.textContent = "no actions"; return; }
  const body = actions.map((a) => {
    const act = a.hold ? "HOLD"
      : `${a.direction} ${a.order.kind} e=${a.order.entry} tp=${a.order.tp} sl=${a.order.sl} rr=${a.order.rr}`;
    return `<tr><td class="sym">${a.strategy_id}</td><td><code>${a.strategy_version || ""}</code></td>` +
           `<td>${act}</td><td class="muted">${a.reason || ""}</td></tr>`;
  }).join("");
  host.innerHTML = `<table class="table"><thead><tr><th>strategy</th><th>version</th>` +
    `<th>action</th><th>reason</th></tr></thead><tbody>${body}</tbody></table>`;
}

function renderChosen(chosen) {
  const host = $("chosen-body");
  if (!chosen) { host.textContent = "HOLD — no strategy produced an order"; return; }
  const o = chosen.order;
  host.innerHTML =
    `<span class="badge ${microClass(chosen.direction)}">${chosen.strategy_id}</span> ` +
    `<span class="badge ${microClass(chosen.direction)}">${chosen.direction} ${o.kind}</span> ` +
    `entry <b>${o.entry}</b> · tp <b>${o.tp}</b> · sl <b>${o.sl}</b> · rr <b>${o.rr}</b>`;
}

function renderEvidence(audit, evolution) {
  const host = $("evidence-body");
  host.innerHTML = "";
  if (audit) {
    const rows = Object.entries(audit.by_strategy || {}).map(([name, b]) =>
      `<tr><td class="sym">${name}</td><td class="num">${b.fills ?? 0}</td>` +
      `<td class="num">${b.win_rate ?? "—"}</td><td class="num">${b.total_r ?? "—"}</td>` +
      `<td class="num">${b.max_drawdown_r ?? "—"}</td></tr>`).join("");
    host.innerHTML = `<div class="muted" style="font-size:11px;margin-bottom:6px">audit ${audit._run_id || ""}</div>` +
      `<table class="table"><thead><tr><th>strategy</th><th class="num">fills</th>` +
      `<th class="num">win</th><th class="num">totalR</th><th class="num">dd</th></tr></thead><tbody>${rows}</tbody></table>`;
  } else {
    host.textContent = "no audit yet";
  }
  if (evolution) {
    host.innerHTML += `<div class="muted" style="margin-top:10px;font-size:12px">evolution ${evolution._run_id || ""}: ` +
      `accepted=<b>${evolution.accepted}</b> — ${evolution.reason || ""}</div>`;
  }
}

function renderConfig(cfg) {
  const ep = cfg.exit_policy || {};
  const host = $("config-body");
  host.innerHTML = [
    ["qty precision", cfg.precision_qty], ["min qty", cfg.min_order_qty],
    ["sl buffer", cfg.sl_slippage_buffer],
    ["breakeven R", ep.breakeven_r], ["trail start", ep.trail_start_r],
    ["trail distance", ep.trail_distance_r], ["partial TP", JSON.stringify(ep.partial_tp || [])],
  ].map(([k, v]) => `<div class="kv"><span>${k}</span><b>${v ?? "—"}</b></div>`).join("");
}

async function runOnce() {
  if (!currentSymbol) return;
  const btn = $("run-btn");
  btn.disabled = true;
  $("status").textContent = "running pipeline (dry-run)…";
  try {
    await api(`/api/v3/run/${currentSymbol}`, { method: "POST" });
    await refresh();
  } catch (err) {
    $("status").textContent = "run failed: " + err.message;
  } finally {
    btn.disabled = false;
  }
}

async function loadLoop() {
  try { renderLoop(await api("/api/v3/loop/status")); } catch (e) { /* ignore */ }
}

function renderLoop(st) {
  const running = !!st.running;
  $("loop-status").textContent =
    (running ? "RUNNING" : "stopped") + (st.dry_run ? " · dry-run" : " · LIVE") +
    (st.updated_at ? " · " + new Date(st.updated_at).toLocaleTimeString() : "");
  $("loop-status").className = "badge " + (running ? (st.dry_run ? "warn" : "bear") : "neutral");
  const pos = st.position;
  $("loop-position").textContent = pos
    ? `position ${pos.status} ${pos.direction} entry=${pos.entry} sl=${pos.sl} tp=${pos.tp} qty=${pos.qty}`
    : (st.error ? "error: " + st.error : "flat");
  const events = st.events || [];
  $("loop-events").textContent = events.slice(-8).map((e) =>
    `#${e.tick} ${e.price} ${e.event} ${JSON.stringify(e.detail)}`).join("  ·  ");
}

async function loopStart() {
  if (!currentSymbol) return;
  const q = new URLSearchParams({
    symbol: currentSymbol, dry_run: $("loop-dry").checked ? "true" : "false",
    cap: $("loop-cap").value, risk: $("loop-risk").value, interval: "60",
  });
  $("loop-status").textContent = "starting…";
  try { await api(`/api/v3/loop/start?${q}`, { method: "POST" }); }
  catch (err) { $("loop-status").textContent = "start failed: " + err.message; }
  await loadLoop();
}

async function loopStop() {
  try { await api("/api/v3/loop/stop", { method: "POST" }); }
  catch (err) { /* ignore */ }
  await loadLoop();
}

$("run-btn").addEventListener("click", runOnce);
$("loop-start").addEventListener("click", loopStart);
$("loop-stop").addEventListener("click", loopStop);
loadSymbols();
loadLoop();
setInterval(refresh, 10000);
setInterval(loadLoop, 5000);
