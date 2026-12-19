/* Step4 dashboard v2 — new read-only pages (bindings / decisions / audits / performance / data / live placeholder). */
(function () {
  "use strict";
  function esc(v) { return String(v == null ? "" : v).replace(/[&<>"']/g, function (c) { return {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]; }); }
  function fmtTs(ms) { if (!ms) return "—"; try { return new Date(Number(ms)).toLocaleString(); } catch (e) { return String(ms); } }
  function fmt(v, n) { if (v == null || !isFinite(Number(v))) return "—"; return Number(v).toFixed(n == null ? 3 : n); }
  function rowNum(v) { return v == null || !isFinite(Number(v)) ? "—" : (Number(v) >= 0 ? "+" : "") + Number(v).toFixed(3); }
  function badge(text, cls) { return '<span class="badge ' + (cls || "neutral") + '">' + esc(text) + '</span>'; }
  function sideBadge(s) { return s === "long" ? badge("LONG", "bull") : s === "short" ? badge("SHORT", "bear") : badge("—", "neutral"); }
  function actionBadge(a) { return a === "enter" ? badge("ENTER", "gold") : badge("HOLD", "neutral"); }
  function outcomeBadge(o) { return o === "tp" ? badge("TP", "bull") : o === "sl" ? badge("SL", "bear") : o === "timeout" ? badge("TIMEOUT", "warn") : badge(o || "—", "neutral"); }
  function api(url, opts) { return fetch(url, Object.assign({headers: {Accept: "application/json"}}, opts || {})).then(function (r) { if (!r.ok) return r.json().then(function (x) { throw new Error(x.detail || ("HTTP " + r.status)); }); return r.json(); }); }
  function banner(el, text, cls) { if (el) el.innerHTML = '<div class="notice ' + (cls || "") + '">' + esc(text) + '</div>'; }
  function bindingsHtml(bindings) {
    var syms = Object.keys(bindings || {});
    if (!syms.length) return '<div class="empty">No symbols bound.</div>';
    return '<div class="grid grid-2">' + syms.map(function (s) {
      var b = bindings[s] || {};
      var rows = (b.strategies || []).map(function (x) {
        return '<tr><td class="mono">' + esc(x.release) + '</td><td class="num">' + esc(x.priority) + '</td><td>' + esc(x.strategy) + '</td><td>' + esc(x.read_mode || "none") + '</td><td>' + esc((x.exit_overlay || {}).mode || "none") + '</td><td class="small muted">' + (x.audit_timeout_macro_bars != null ? esc(x.audit_timeout_macro_bars) + " macro bars" : "profile default") + '</td></tr>';
      }).join("");
      return '<section class="card"><div class="card-head"><h3>' + esc(s) + '</h3><span class="badge neutral">' + esc((b.portfolio || {}).max_positions || 1) + ' position · ' + esc((b.portfolio || {}).selection || "priority") + '</span></div>' +
        '<table class="table"><thead><tr><th>Release</th><th class="num">Priority</th><th>Strategy</th><th>Read</th><th>Exit overlay</th><th>Audit timeout</th></tr></thead><tbody>' + (rows || '<tr><td colspan="6" class="muted">No strategies</td></tr>') + '</tbody></table></section>';
    }).join("") + '</div>';
  }
  function decisionTable(rows, clickable) {
    if (!rows || !rows.length) return '<div class="empty">No decisions yet. Run Step4 strategy_decision / portfolio_decision first.</div>';
    return '<table class="table"><thead><tr><th>Time</th><th>Symbol</th><th>Release</th><th class="num">Priority</th><th>Side</th><th>Action</th><th>Suppressed</th><th>Outcome</th></tr></thead><tbody>' + rows.map(function (r) {
      var a = r.audit; var out = a ? outcomeBadge(a.exit_reason) + ' <span class="mono">' + rowNum(a.pnl_r) + 'R</span>' : '<span class="muted">—</span>';
      return '<tr' + (clickable ? ' data-dec="' + esc(r.symbol + "|" + r.key) + '" style="cursor:pointer"' : '') + '><td class="mono">' + esc(fmtTs(r.ts)) + '</td><td class="mono">' + esc(r.symbol) + '</td><td class="mono">' + esc(r.release || "—") + '</td><td class="num">' + esc(r.priority == null ? "—" : r.priority) + '</td><td>' + sideBadge(r.side) + '</td><td>' + actionBadge(r.action) + '</td><td class="small muted">' + esc((r.suppressed_by_priority || []).join(", ") || "—") + '</td><td>' + out + '</td></tr>';
    }).join("") + '</tbody></table>';
  }
  function auditTable(rows) {
    if (!rows || !rows.length) return '<div class="empty">No resolved outcome audits yet. Audit runs need future raw bars + portfolio_decision / strategy_decision source.</div>';
    return '<table class="table"><thead><tr><th>Decision TS</th><th>Exit TS</th><th>Symbol</th><th>Release</th><th class="num">Priority</th><th>Side</th><th>Outcome</th><th class="num">R</th><th>Basis</th><th class="num">Bars</th></tr></thead><tbody>' + rows.map(function (r) {
      return '<tr data-audit="' + esc(r.key || "") + '" style="cursor:pointer"><td class="mono">' + esc(fmtTs(r.ts)) + '</td><td class="mono">' + esc(fmtTs(r.exit_ts)) + '</td><td class="mono">' + esc(r.symbol) + '</td><td class="mono">' + esc(r.release || "—") + '</td><td class="num">' + esc(r.priority == null ? "—" : r.priority) + '</td><td>' + sideBadge(r.side) + '</td><td>' + outcomeBadge(r.exit_reason) + '</td><td class="num mono">' + rowNum(r.pnl_r) + '</td><td>' + (r.counterfactual ? badge("selected / counterfactual", "warn") : badge(r.basis || "—", "neutral")) + '</td><td class="num">' + esc(r.bars_held == null ? "—" : r.bars_held) + '</td></tr>';
    }).join("") + '</tbody></table>';
  }
  function tableRows(rows) { return rows && rows.length ? rows.map(function (r) { return '<tr><td class="mono">' + esc(r.name || r.release || "—") + '</td><td class="num">' + esc(r.n) + '</td><td class="num">' + rowNum(r.net_r) + '</td><td class="num">' + (r.win_rate == null ? "—" : (r.win_rate * 100).toFixed(1) + "%") + '</td></tr>'; }).join("") : '<tr><td colspan="3" class="muted">No data</td></tr>'; }

  async function initOverview() {
    banner("v2-banner", "Research / decision-data plane. Outcome audit basis = selected decision (counterfactual); Step4 live / order management not wired.", "warn");
    try {
      var data = await api("/api/step4/overview"); var perf = await api("/api/step4/performance");
      document.getElementById("v2-bindings").innerHTML = bindingsHtml(data.bindings || {});
      var k = [["Resolved audits", perf.n, "n"], ["Net R", rowNum(perf.net_r), "counterfactual"], ["Profit factor", fmt(perf.pf), "PF"], ["Worst trade", rowNum(perf.worst_r), "R"]];
      document.getElementById("v2-kpis").innerHTML = k.map(function (x) { return '<section class="card"><div class="stat"><span class="label">' + esc(x[0]) + '</span><span class="value mono">' + esc(x[1]) + '</span><span class="meta">' + esc(x[2]) + '</span></div></section>'; }).join("");
      var d = data.per_symbol || {}; var lrows = []; var arows = [];
      Object.keys(d).forEach(function (s) { if (d[s].latest_decision) lrows.push(d[s].latest_decision); if (d[s].latest_audit) arows.push(d[s].latest_audit); });
      lrows.sort(function (a, b) { return b.ts - a.ts; }); arows.sort(function (a, b) { return b.ts - a.ts; });
      document.getElementById("v2-latest-decisions").innerHTML = decisionTable(lrows, true);
      document.getElementById("v2-latest-audits").innerHTML = auditTable(arows);
      document.querySelectorAll("#v2-latest-decisions tr[data-dec]").forEach(function (tr) { tr.onclick = function () { location.href = "/decisions"; }; });
    } catch (e) { banner("v2-banner", "Load failed: " + e.message, "warn"); }
  }

  async function initDecisions() {
    async function load() {
      var sym = document.getElementById("d2-symbol").value; var act = document.getElementById("d2-action").value;
      var q = "?limit=200" + (sym ? "&symbol=" + encodeURIComponent(sym) : "") + (act ? "&action=" + encodeURIComponent(act) : "");
      var d = await api("/api/step4/decisions" + q);
      var sel = document.getElementById("d2-symbol");
      if (sel.options.length <= 1) (d.symbols || []).forEach(function (s) { var o = document.createElement("option"); o.value = s; o.textContent = s; sel.appendChild(o); });
      document.getElementById("d2-count").textContent = d.total + " decisions";
      document.getElementById("d2-body").innerHTML = decisionTable(d.rows || [], true);
      document.querySelectorAll("#d2-body tr[data-dec]").forEach(function (tr) { tr.onclick = function () { var a = tr.getAttribute("data-dec").split("|"); showDecision(a[0], a[1]); }; });
    }
    async function showDecision(sym, key) {
      var box = document.getElementById("d2-detail"); box.innerHTML = '<div class="empty">Loading…</div>';
      try {
        var d = await api("/api/step4/decision/" + encodeURIComponent(sym) + "/" + encodeURIComponent(key));
        var sel = d.selected; var audit = d.audit;
        var html = '<div class="row wrap" style="margin-bottom:10px">' + badge(sym, "neutral") + actionBadge(d.action) + (sel ? sideBadge(sel.side) : "") + (sel ? badge(sel.release, "gold") : "") + (d.source_stage ? badge(d.source_stage, "neutral") : "") + '</div>';
        if (sel) {
          var oi = sel.order_intent || {};
          html += '<div class="section-head"><h2>Selected order</h2><span class="hint">唯一可执行 proposal</span></div><div class="grid grid-4">' +
            [["Release", sel.release], ["Priority", sel.priority], ["Side", sel.side], ["Entry ref", fmt(oi.entry, 2)], ["Stop loss", fmt(oi.stop_loss, 2)], ["Take profit", fmt(oi.take_profit, 2)], ["Order type", oi.order_type || "market"], ["Decision key", String(sel.decision_key || "").slice(0, 12) + "…"]].map(function (x) { return '<div class="stat"><span class="label">' + esc(x[0]) + '</span><span class="value" style="font-size:13px">' + esc(x[1]) + '</span></div>'; }).join("") + '</div>';
        } else { html += '<div class="notice">No selected order — all candidates HOLD.</div>'; }
        html += '<div class="section-head"><h2>Candidates</h2><span class="hint">priority order</span></div>' + '<div class="table-wrap"><table class="table"><thead><tr><th>#</th><th>Release</th><th class="num">Priority</th><th>Action</th><th>Side</th><th>Entry</th><th>SL</th><th>TP</th><th>Suppressed</th></tr></thead><tbody>' + (d.candidates || []).map(function (c) { var dd = c.decision || {}; var oi = dd.order_intent || {}; return '<tr><td>' + esc(c.priority) + '</td><td class="mono">' + esc(c.release) + '</td><td class="num">' + esc(c.priority) + '</td><td>' + actionBadge(dd.action || "hold") + '</td><td>' + esc(dd.side || "—") + '</td><td class="mono">' + fmt(oi.entry, 2) + '</td><td class="mono">' + fmt(oi.stop_loss, 2) + '</td><td class="mono">' + fmt(oi.take_profit, 2) + '</td><td>' + ((d.suppressed_by_priority || []).indexOf(c.release) >= 0 ? badge("by priority", "warn") : "") + '</td></tr>'; }).join("") + '</tbody></table></div>';
        html += '<div class="section-head"><h2>Outcome audit</h2></div>' + (audit ? '<div class="notice ' + (audit.exit_reason === "tp" ? "" : "warn") + '">' + outcomeBadge(audit.exit_reason) + ' <span class="mono">' + rowNum(audit.pnl_r) + 'R</span> · ' + esc(audit.basis || "") + (audit.counterfactual ? " · counterfactual" : "") + '</div>' : '<div class="empty">No resolved outcome audit for this decision yet.</div>');
        html += '<details class="fold" style="margin-top:12px"><summary>Debug / keys</summary><pre class="raw">' + esc(JSON.stringify({symbol: sym, key: key, source_stage: d.source_stage, source_payload: d.source_payload}, null, 2)) + '</pre></details>';
        box.innerHTML = html;
      } catch (e) { box.innerHTML = '<div class="notice warn">Load failed: ' + esc(e.message) + '</div>'; }
    }
    document.getElementById("d2-symbol").onchange = load; document.getElementById("d2-action").onchange = load; document.getElementById("d2-refresh").onclick = load;
    await load();
  }

  async function initAudits() {
    var last = [];
    async function load() {
      var sym = document.getElementById("a2-symbol").value; var out = document.getElementById("a2-outcome").value;
      var q = "?" + (sym ? "symbol=" + encodeURIComponent(sym) : "") + (out ? (sym ? "&" : "") + "outcome=" + encodeURIComponent(out) : "");
      var d = await api("/api/step4/audits" + q); last = d.rows || [];
      var sel = document.getElementById("a2-symbol"); if (sel.options.length <= 1) (d.symbols || []).forEach(function (s) { var o = document.createElement("option"); o.value = s; o.textContent = s; sel.appendChild(o); });
      document.getElementById("a2-body").innerHTML = auditTable(last);
      document.querySelectorAll("#a2-body tr[data-audit]").forEach(function (tr) { tr.onclick = function () { var r = last.filter(function (x) { return x.key === tr.getAttribute("data-audit"); })[0]; if (r) document.getElementById("a2-detail").innerHTML = '<pre class="raw">' + esc(JSON.stringify(r, null, 2)) + '</pre>'; }; });
    }
    document.getElementById("a2-symbol").onchange = load; document.getElementById("a2-outcome").onchange = load; document.getElementById("a2-refresh").onclick = load;
    document.getElementById("a2-run").onclick = async function () {
      var sym = document.getElementById("a2-symbol").value || "BTCUSDT"; var note = document.getElementById("a2-note"); note.textContent = "running audit…";
      try { var r = await api("/api/step4/audits/run?symbol=" + encodeURIComponent(sym), {method: "POST"}); note.textContent = "audit " + sym + ": resolved=" + r.resolved + " written=" + r.written + " open=" + r.open + " pending=" + r.pending; await load(); } catch (e) { note.textContent = "audit failed: " + e.message; }
    };
    await load();
  }

  async function initPerformance() {
    var d = await api("/api/step4/performance");
    var k = [["Resolved n", d.n], ["Net R", rowNum(d.net_r)], ["PF", fmt(d.pf)], ["Worst R", rowNum(d.worst_r)], ["Avg R", rowNum(d.avg_r)], ["Max DD", fmt(d.max_dd_r)], ["Win", d.win_rate == null ? "—" : (d.win_rate * 100).toFixed(1) + "%"], ["Fee R", fmt(d.fee_r)]];
    document.getElementById("p2-kpis").innerHTML = k.map(function (x) { return '<section class="card"><div class="stat"><span class="label">' + esc(x[0]) + '</span><span class="value mono" style="font-size:16px">' + esc(x[1]) + '</span></div></section>'; }).join("");
    var eq = d.equity || []; var svg = document.getElementById("p2-equity"); var W = 900, H = 260;
    if (eq.length > 1) {
      var rs = eq.map(function (p) { return p.r; }); var mn = Math.min(0, Math.min.apply(null, rs)); var mx = Math.max(0, Math.max.apply(null, rs)); var span = (mx - mn) || 1;
      var pts = eq.map(function (p, i) { return (i * W / (eq.length - 1)).toFixed(1) + "," + (H - 20 - ((p.r - mn) / span) * (H - 40)).toFixed(1); }).join(" ");
      var y0 = H - 20 - ((0 - mn) / span) * (H - 40);
      svg.innerHTML = '<line x1="0" y1="' + y0 + '" x2="' + W + '" y2="' + y0 + '" stroke="#324258" stroke-dasharray="4 4"/><polyline fill="none" stroke="#d4a348" stroke-width="2" points="' + pts + '"/>';
    } else { svg.innerHTML = '<text x="20" y="40" fill="#7f90a8" font-size="12">Not enough resolved audits</text>'; }
    document.getElementById("p2-release").innerHTML = tableRows(Object.keys(d.by_release || {}).map(function (k) { return Object.assign({name: k}, d.by_release[k]); }));
    var g = Object.keys(d.by_outcome || {}).map(function (k) { return Object.assign({name: "outcome:" + k}, d.by_outcome[k]); }).concat(Object.keys(d.by_side || {}).map(function (k) { return Object.assign({name: "side:" + k}, d.by_side[k]); }));
    document.getElementById("p2-groups").innerHTML = tableRows(g);
    document.getElementById("p2-trades").innerHTML = (d.trades || []).map(function (r) { return '<tr><td class="mono">' + esc(fmtTs(r.exit_ts || r.ts)) + '</td><td class="mono">' + esc(r.symbol) + '</td><td class="mono">' + esc(r.release || "—") + '</td><td>' + sideBadge(r.side) + '</td><td>' + outcomeBadge(r.exit_reason) + '</td><td class="num mono">' + rowNum(r.pnl_r) + '</td><td>' + badge("selected / counterfactual", "warn") + '</td></tr>'; }).join("") || '<tr><td colspan="7" class="muted">No resolved audits</td></tr>';
  }

  async function initData() {
    var d = await api("/api/step4/data");
    var p = d.profile || {};
    document.getElementById("data2-profile").innerHTML = [["Profile", p.id], ["Micro / macro", (p.micro || "—") + " / " + (p.macro || "—")], ["Decision interval", (p.decision_interval_minutes || "—") + " min"], ["Audit timeout", (p.audit_timeout_macro_bars == null ? "—" : p.audit_timeout_macro_bars + " macro bars")]].map(function (x) { return '<section class="card"><div class="stat"><span class="label">' + esc(x[0]) + '</span><span class="value" style="font-size:16px">' + esc(x[1]) + '</span></div></section>'; }).join("");
    document.getElementById("data2-bindings").innerHTML = bindingsHtml(d.bindings || {});
    var rows = Object.keys(d.symbols || {}).map(function (s) { var x = d.symbols[s] || {}; var c = x.decisions || {}; return '<tr><td class="mono">' + esc(s) + '</td><td class="num">' + esc(x.observations) + '</td><td class="mono small">' + esc(x.first || "—") + '</td><td class="mono small">' + esc(x.last || "—") + '</td><td class="num">' + esc(x.reads) + '</td><td class="num">' + esc(c.portfolio_decision || 0) + '</td><td class="num">' + esc(c.strategy_decision || 0) + '</td><td class="num">' + esc(c.portfolio_outcome_audit || 0) + '</td></tr>'; }).join("");
    document.getElementById("data2-symbols").innerHTML = rows;
    var warns = ["Step3 observation_read: disabled in canonical data (read_mode none; reads=0). Old 180d reads archived under research/step4/archive/step3_reads_180d/.",
      "Outcome audits are selected-decision counterfactual; actual execution audit is not wired.",
      "Old dashboard (Live / Run / Evolution / legacy audit) is not the Step4 source of truth; new pages read only Step4 artifacts."];
    document.getElementById("data2-warnings").innerHTML = '<ul style="margin:6px 0 0 18px">' + warns.map(function (w) { return '<li class="small muted" style="margin:4px 0">' + esc(w) + '</li>'; }).join("") + '</ul>';
  }

  async function initLive() {
    var d = await api("/api/step4/live");
    document.getElementById("live2-status").innerHTML = '<div class="notice warn"><b>Step4 live not wired yet.</b><br>' + esc(d.message || "") + '</div>';
    document.getElementById("live2-bindings").innerHTML = bindingsHtml(d.bindings || {});
  }

  document.addEventListener("DOMContentLoaded", function () {
    var p = location.pathname.replace(/\/$/, "");
    try {
      if (p === "/overview" || p === "") initOverview();
      else if (p === "/decisions") initDecisions();
      else if (p === "/audits") initAudits();
      else if (p === "/performance") initPerformance();
      else if (p === "/data") initData();
      else if (p === "/live") initLive();
    } catch (e) { console.error(e); }
  });
})();
