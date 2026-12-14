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
  span.className = "badge " + (cls || "");
  span.textContent = text;
  return span;
}

function macroClass(macro) {
  if (macro === "TREND_UP") return "up";
  if (macro === "TREND_DOWN") return "down";
  if (macro === "RANGE") return "range";
  return "hold";
}

function microClass(micro) {
  if (!micro || micro.startsWith("LONG")) return "up";
  if (micro.startsWith("SHORT")) return "down";
  return "hold";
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
    const data = await api(`/api/v3/overview/${currentSymbol}`);
    renderOverview(data);
    $("status").textContent = "updated " + new Date().toLocaleTimeString();
  } catch (err) {
    $("status").textContent = "error: " + err.message;
  }
}

function renderOverview(data) {
  const decision = data.decision || {};
  renderMarket(data.symbol, decision);
  renderRead(decision.read || {});
  renderStrategies(decision.actions || []);
  renderChosen(decision.chosen);
  renderExecution(decision.execution);
  renderEvidence(data.audit, data.evolution);
  renderConfig(data.config || {});
}

function renderMarket(symbol, decision) {
  const price = decision.price || {};
  $("market-price").textContent =
    `macro_close=${price.macro_close ?? "—"}  micro_close=${price.micro_close ?? "—"}  ` +
    `run=${decision._run_id || "—"}  ${decision.generated_at || ""}`;
  const shots = $("market-shots");
  shots.innerHTML = "";
  const runId = decision._run_id;
  if (!runId) { shots.textContent = "no run yet"; return; }
  for (const which of ["macro", "micro"]) {
    const fig = document.createElement("figure");
    const img = document.createElement("img");
    img.src = `/api/v3/snapshot/${symbol}/${runId}/${which}`;
    img.alt = which + " snapshot";
    const cap = document.createElement("figcaption");
    cap.textContent = which;
    fig.appendChild(img); fig.appendChild(cap);
    shots.appendChild(fig);
  }
}

function renderRead(read) {
  const badges = $("read-badges");
  badges.innerHTML = "";
  badges.appendChild(badge("macro: " + (read.macro || "—"), macroClass(read.macro)));
  badges.appendChild(badge("micro: " + (read.micro || "—"), microClass(read.micro)));
  if (read.macro_confidence) badges.appendChild(badge("conf: " + read.macro_confidence, "conf"));
  $("read-reasoning").textContent = read.reasoning || "—";
}

function renderStrategies(actions) {
  const host = $("strategies-list");
  host.innerHTML = "";
  if (!actions.length) { host.textContent = "no actions"; return; }
  const table = document.createElement("table");
  table.innerHTML = "<thead><tr><th>strategy</th><th>version</th><th>action</th><th>reason</th></tr></thead>";
  const body = document.createElement("tbody");
  for (const a of actions) {
    const tr = document.createElement("tr");
    const actionText = a.hold ? "HOLD"
      : `${a.direction} ${a.order.kind} entry=${a.order.entry} tp=${a.order.tp} sl=${a.order.sl} rr=${a.order.rr}`;
    tr.innerHTML = `<td>${a.strategy_id}</td><td><code>${a.strategy_version || ""}</code></td>`;
    const td1 = document.createElement("td"); td1.textContent = actionText;
    const td2 = document.createElement("td"); td2.className = "muted"; td2.textContent = a.reason || "";
    tr.appendChild(td1); tr.appendChild(td2);
    body.appendChild(tr);
  }
  table.appendChild(body);
  host.appendChild(table);
}

function renderChosen(chosen) {
  const host = $("chosen-body");
  if (!chosen) { host.textContent = "HOLD — no strategy produced an order"; return; }
  const o = chosen.order;
  host.innerHTML =
    `<span class="badge ${microClass(chosen.direction)}">${chosen.strategy_id}</span>` +
    `<span class="badge ${microClass(chosen.direction)}">${chosen.direction} ${o.kind}</span> ` +
    `entry=<code>${o.entry}</code> tp=<code>${o.tp}</code> sl=<code>${o.sl}</code> rr=<code>${o.rr}</code>`;
}

function renderExecution(exec) {
  const host = $("execution-body");
  if (!exec) { host.textContent = "not executed (dry-run)"; return; }
  host.textContent = JSON.stringify(exec, null, 2);
}

function renderEvidence(audit, evolution) {
  const host = $("evidence-body");
  host.innerHTML = "";
  if (audit) {
    const by = audit.by_strategy || {};
    const rows = Object.entries(by).map(([name, b]) =>
      `<tr><td>${name}</td><td>${b.fills ?? 0}</td><td>${b.win_rate ?? "—"}</td>` +
      `<td>${b.total_r ?? "—"}</td><td>${b.max_drawdown_r ?? "—"}</td></tr>`).join("");
    host.innerHTML += `<h3>Audit ${audit._run_id || ""}</h3>` +
      `<table><thead><tr><th>strategy</th><th>fills</th><th>win</th><th>totalR</th><th>dd</th></tr></thead>` +
      `<tbody>${rows}</tbody></table>`;
  } else { host.innerHTML += "<p class='muted'>no audit yet</p>"; }
  if (evolution) {
    host.innerHTML += `<h3>Evolution ${evolution._run_id || ""}</h3>` +
      `<p>accepted=<b>${evolution.accepted}</b> — ${evolution.reason || ""}</p>`;
  }
}

function renderConfig(cfg) {
  const host = $("config-body");
  const ep = cfg.exit_policy || {};
  host.innerHTML =
    `<code>qty_prec=${cfg.precision_qty}</code> ` +
    `<code>min_qty=${cfg.min_order_qty}</code> ` +
    `<code>sl_buffer=${cfg.sl_slippage_buffer}</code><br>` +
    `exit: breakeven_r=<code>${ep.breakeven_r}</code> ` +
    `trail_start=<code>${ep.trail_start_r}</code> trail_dist=<code>${ep.trail_distance_r}</code> ` +
    `partial=<code>${JSON.stringify(ep.partial_tp || [])}</code>`;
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

$("run-btn").addEventListener("click", runOnce);
loadSymbols();
setInterval(refresh, 10000);
