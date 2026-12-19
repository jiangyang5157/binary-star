/* Step4 dashboard v2 — new read-only pages (bindings / decisions / audits / performance / data / live placeholder). */
(function () {
  "use strict";
  function reportClientError(payload) {
    try {
      fetch("/api/step4/client-error", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(payload)}).catch(function () {});
    } catch (e) { /* never break UI */ }
  }
  window.addEventListener("error", function (e) {
    reportClientError({page: location.pathname, message: (e && e.message) || String((e && e.error) || ""), source: (e && e.filename) || "", line: e && e.lineno, column: e && e.colno, stack: (e && e.error && e.error.stack) || ""});
  });
  window.addEventListener("unhandledrejection", function (e) {
    var r = e && e.reason; reportClientError({page: location.pathname, message: "unhandledrejection: " + String((r && r.message) || r || ""), stack: (r && r.stack) || ""});
  });
  function esc(v) { return String(v == null ? "" : v).replace(/[&<>"']/g, function (c) { return {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]; }); }
  function fmtTs(ms) { if (!ms) return "—"; try { return new Date(Number(ms)).toLocaleString(); } catch (e) { return String(ms); } }
  function fmt(v, n) { if (v == null || !isFinite(Number(v))) return "—"; return Number(v).toFixed(n == null ? 3 : n); }
  function fmtFileTs(x) { if (!x) return "—"; var m = String(x).match(/^(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})/); if (!m) return String(x); return m[1] + "-" + m[2] + "-" + m[3] + " " + m[4] + ":" + m[5]; }
  function rowNum(v) { return v == null || !isFinite(Number(v)) ? "—" : (Number(v) >= 0 ? "+" : "") + Number(v).toFixed(3); }
  function badge(text, cls) { return '<span class="badge ' + (cls || "neutral") + '">' + esc(text) + '</span>'; }
  function sideBadge(s) { s = String(s == null ? "" : s).toLowerCase(); return s === "long" ? badge("LONG", "bull") : s === "short" ? badge("SHORT", "bear") : badge("—", "neutral"); }
  function actionBadge(a) { return a === "enter" ? badge("ENTER", "gold") : badge("HOLD", "neutral"); }
  function outcomeBadge(o) { return o === "tp" ? badge("TP", "bull") : o === "sl" ? badge("SL", "bear") : o === "timeout" ? badge("TIMEOUT", "warn") : badge(o || "—", "neutral"); }
  function api(url, opts) { return fetch(url, Object.assign({headers: {Accept: "application/json"}}, opts || {})).then(function (r) { if (!r.ok) return r.json().then(function (x) { throw new Error(x.detail || ("HTTP " + r.status)); }); return r.json(); }); }
  function banner(el, text, cls) { if (typeof el === "string") el = document.getElementById(el); if (el) el.innerHTML = '<div class="notice ' + (cls || "") + '">' + esc(text) + '</div>'; }
  function bindingsHtml(bindings) {
    var syms = Object.keys(bindings || {});
    if (!syms.length) return '<div class="empty">No symbols bound.</div>';
    return '<div class="grid grid-2">' + syms.map(function (s) {
      var b = bindings[s] || {};
      var rows = (b.strategies || []).map(function (x) {
        return '<tr><td class="mono" data-label="Release">' + esc(x.release) + '</td><td class="num" data-label="Priority">' + esc(x.priority) + '</td><td data-label="Strategy">' + esc(x.strategy) + '</td><td data-label="Read">' + esc(x.read_mode || "none") + '</td><td data-label="Exit overlay">' + esc((x.exit_overlay || {}).mode || "none") + '</td><td class="small muted" data-label="Audit timeout" title="macro bars (t1 = next micro open)">' + (x.audit_timeout_macro_bars != null ? esc(x.audit_timeout_macro_bars) + " bars" : "—") + '</td></tr>';
      }).join("");
      return '<section class="card"><div class="card-head"><h3>' + esc(s) + '</h3><span class="badge neutral">' + esc((b.portfolio || {}).max_positions || 1) + ' position · ' + esc((b.portfolio || {}).selection || "priority") + '</span></div>' +
        '<table class="table"><thead><tr><th>Release</th><th class="num">Priority</th><th>Strategy</th><th>Read</th><th>Exit overlay</th><th>Audit timeout</th></tr></thead><tbody>' + (rows || '<tr><td colspan="6" class="muted">No strategies</td></tr>') + '</tbody></table></section>';
    }).join("") + '</div>';
  }
  function decisionRows(rows, clickable, withSource) {
    if (!rows || !rows.length) return '<tr><td colspan="' + (withSource ? 9 : 8) + '" class="muted" style="padding:24px;text-align:center">No decisions for this filter. Generate strategy decisions first or switch Action.</td></tr>';
    return rows.map(function (r) {
      var a = r.audit; var out = a ? outcomeBadge(a.exit_reason) + ' <span class="mono">' + rowNum(a.pnl_r) + 'R</span>' : '<span class="muted">—</span>';
      return '<tr' + (clickable ? ' data-dec="' + esc(r.symbol + "|" + r.key) + '" style="cursor:pointer"' : '') + '><td class="mono" data-label="Time">' + esc(fmtTs(r.ts)) + '</td><td class="mono" data-label="Symbol">' + esc(r.symbol) + '</td>' + (withSource ? '<td data-label="Source">' + badge(r.source_stage === "portfolio_decision" ? "portfolio" : "single", "neutral") + '</td>' : '') + '<td class="mono" data-label="Release">' + esc(r.release || "—") + '</td><td class="num" data-label="Priority">' + esc(r.priority == null ? "—" : r.priority) + '</td><td data-label="Side">' + sideBadge(r.side) + '</td><td data-label="Action">' + actionBadge(r.action) + '</td><td class="small muted" data-label="Suppressed">' + esc((r.suppressed_by_priority || []).join(", ") || "—") + '</td><td data-label="Outcome">' + out + '</td></tr>';
    }).join("");
  }
  function decisionTable(rows, clickable, withSource) {
    if (!rows || !rows.length) return '<div class="empty">No decisions yet. Generate strategy decisions first.</div>';
    return '<table class="table"><thead><tr><th>Time</th><th>Symbol</th>' + (withSource ? '<th>Source</th>' : '') + '<th>Release</th><th class="num">Priority</th><th>Side</th><th>Action</th><th>Suppressed</th><th>Outcome</th></tr></thead><tbody>' + decisionRows(rows, clickable, withSource) + '</tbody></table>';
  }
  function auditRows(rows) {
    if (!rows || !rows.length) return '<tr><td colspan="10" class="muted" style="padding:24px;text-align:center">No resolved outcome audits yet. Audit runs need future raw bars + portfolio_decision / strategy_decision source.</td></tr>';
    return rows.map(function (r) {
      return '<tr data-audit="' + esc(r.key || "") + '" style="cursor:pointer"><td class="mono" data-label="Decision TS">' + esc(fmtTs(r.ts)) + '</td><td class="mono" data-label="Exit TS">' + esc(fmtTs(r.exit_ts)) + '</td><td class="mono" data-label="Symbol">' + esc(r.symbol) + '</td><td class="mono" data-label="Release">' + esc(r.release || "—") + '</td><td class="num" data-label="Priority">' + esc(r.priority == null ? "—" : r.priority) + '</td><td data-label="Side">' + sideBadge(r.side) + '</td><td data-label="Outcome">' + outcomeBadge(r.exit_reason) + '</td><td class="num mono" data-label="R">' + rowNum(r.pnl_r) + '</td><td data-label="Basis">' + (r.actual ? badge("ACTUAL (paper)", "bull") : r.counterfactual ? badge("selected / counterfactual", "warn") : badge(r.basis || "—", "neutral")) + '</td><td class="num" data-label="Bars">' + esc(r.bars_held == null ? "—" : r.bars_held) + '</td></tr>';
    }).join("");
  }
  function auditTable(rows) {
    if (!rows || !rows.length) return '<div class="empty">No resolved outcome audits yet. Audit runs need future raw bars + portfolio_decision / strategy_decision source.</div>';
    return '<table class="table"><thead><tr><th>Decision TS</th><th>Exit TS</th><th>Symbol</th><th>Release</th><th class="num">Priority</th><th>Side</th><th>Outcome</th><th class="num">R</th><th>Basis</th><th class="num">Bars</th></tr></thead><tbody>' + auditRows(rows) + '</tbody></table>';
  }
  function tableRows(rows) { return rows && rows.length ? rows.map(function (r) { return '<tr><td class="mono" data-label="Name">' + esc(r.name || r.release || "—") + '</td><td class="num" data-label="n">' + esc(r.n) + '</td><td class="num" data-label="Net R">' + rowNum(r.net_r) + '</td><td class="num" data-label="Win">' + (r.win_rate == null ? "—" : (r.win_rate * 100).toFixed(1) + "%") + '</td></tr>'; }).join("") : '<tr><td colspan="4" class="muted">No data</td></tr>'; }

  async function initOverview() {
    try {
      var live = await api("/api/step4/live");
      var running = Object.keys(live.sessions || {}).filter(function (s) { return (live.sessions[s] || {}).running; });
      var liveMsg = live.live_enabled ? ("LIVE ENABLED" + (running.length ? " · running " + running.join(", ") : " · no session running")) : "LIVE DISABLED (no real orders)";
      banner("v2-banner", "Research selected counterfactual + actual execution (executed_order, paper/live). " + liveMsg + ".", "warn");
      var data = await api("/api/step4/overview"); var perf = await api("/api/step4/performance");
      var perfA = await api("/api/step4/performance?basis=actual");
      var dec = await api("/api/step4/decisions?limit=6&action=enter"); var aud = await api("/api/step4/audits?limit=6");
      if (!(dec.rows || []).length) dec = await api("/api/step4/decisions?limit=6");
      document.getElementById("v2-bindings").innerHTML = bindingsHtml(data.bindings || {});
      var k = [["Resolved audits", perf.n, "n"], ["Net R", rowNum(perf.net_r), "counterfactual"], ["Profit factor", fmt(perf.pf), "PF"], ["Worst trade", rowNum(perf.worst_r), "R"]];
      document.getElementById("v2-kpis").innerHTML = k.map(function (x) { return '<section class="card"><div class="stat"><span class="label">' + esc(x[0]) + '</span><span class="value mono">' + esc(x[1]) + '</span><span class="meta">' + esc(x[2]) + '</span></div></section>'; }).join("");
      document.getElementById("v2-latest-decisions").innerHTML = decisionTable(dec.rows || [], true);
      document.getElementById("v2-latest-audits").innerHTML = auditTable(aud.rows || []);
      var ak = [["Actual closed", perfA.n], ["Actual net R", rowNum(perfA.net_r)], ["Actual PF", fmt(perfA.pf)], ["Actual worst", rowNum(perfA.worst_r)]];
      document.getElementById("v2-actual-kpis").innerHTML = ak.map(function (x) { return '<section class="card"><div class="stat"><span class="label">' + esc(x[0]) + '</span><span class="value mono">' + esc(x[1]) + '</span><span class="meta">executed_order · paper/live</span></div></section>'; }).join("");
      var aa = []; Object.keys(data.per_symbol || {}).forEach(function (s) { if (data.per_symbol[s].latest_actual) aa.push(data.per_symbol[s].latest_actual); });
      aa.sort(function (a, b) { return (b.exit_ts || b.ts) - (a.exit_ts || a.ts); });
      document.getElementById("v2-latest-actual").innerHTML = auditTable(aa);
      document.querySelectorAll("#v2-latest-decisions tr[data-dec]").forEach(function (tr) { tr.onclick = function () { location.href = "/decisions"; }; });
      document.querySelectorAll("#v2-latest-audits tr[data-audit]").forEach(function (tr) { tr.onclick = function () { location.href = "/audits"; }; });
    } catch (e) { banner("v2-banner", "Load failed: " + e.message, "warn"); }
  }

  async function initDecisions() {
    var offset = 0, limit = 100, total = 0;
    function renderPager(rowsLen) {
      var pager = document.getElementById("d2-pager");
      if (!pager) return;
      var pages = Math.max(1, Math.ceil(total / limit));
      if (offset >= total && total > 0) offset = Math.max(0, Math.floor((total - 1) / limit) * limit);
      var from = total ? offset + 1 : 0, to = Math.min(total, offset + rowsLen);
      pager.innerHTML = '<button class="btn sm" id="d2-first"' + (offset <= 0 ? ' disabled' : '') + '>« First</button>' +
        '<button class="btn sm" id="d2-prev"' + (offset <= 0 ? ' disabled' : '') + '>← Prev</button>' +
        '<span class="small muted">' + (total ? from + '–' + to + ' / ' + total : '0 / 0') + ' · page ' + (Math.floor(offset / limit) + 1) + ' / ' + pages + '</span>' +
        '<button class="btn sm" id="d2-next"' + (offset + limit >= total ? ' disabled' : '') + '>Next →</button>' +
        '<button class="btn sm" id="d2-last"' + (offset + limit >= total ? ' disabled' : '') + '>Last »</button>' +
        '<span class="spacer"></span><label class="small muted" for="d2-pagesize">Per page</label>' +
        '<select class="input" id="d2-pagesize" aria-label="Rows per page"><option value="50"' + (limit === 50 ? ' selected' : '') + '>50</option><option value="100"' + (limit === 100 ? ' selected' : '') + '>100</option><option value="250"' + (limit === 250 ? ' selected' : '') + '>250</option></select>' +
        '<span class="small muted">latest first</span>';
      document.getElementById("d2-first").onclick = function () { offset = 0; load(); };
      document.getElementById("d2-prev").onclick = function () { offset = Math.max(0, offset - limit); load(); };
      document.getElementById("d2-next").onclick = function () { offset += limit; load(); };
      document.getElementById("d2-last").onclick = function () { offset = Math.max(0, (pages - 1) * limit); load(); };
      document.getElementById("d2-pagesize").onchange = function (e) { limit = Number(e.target.value || 100); offset = 0; load(); };
    }
    async function load() {
      var sym = document.getElementById("d2-symbol").value; var act = document.getElementById("d2-action").value;
      var q = "?limit=" + limit + "&offset=" + offset + (sym ? "&symbol=" + encodeURIComponent(sym) : "") + (act ? "&action=" + encodeURIComponent(act) : "");
      var d = await api("/api/step4/decisions" + q); total = d.total;
      if (offset >= total && total > 0) { offset = Math.max(0, Math.floor((total - 1) / limit) * limit); return load(); }
      var sel = document.getElementById("d2-symbol");
      if (sel.options.length <= 1) (d.symbols || []).forEach(function (s) { var o = document.createElement("option"); o.value = s; o.textContent = s; sel.appendChild(o); });
      var c = d.counts || {};
      document.getElementById("d2-count").textContent = (sym || act) ? (d.total + " filtered / " + (c.all != null ? c.all : d.total) + " total · " + (c.enter != null ? c.enter + " ENTER · " + c.hold + " HOLD" : "")) : ((c.enter != null ? c.enter + " ENTER · " + c.hold + " HOLD · " : "") + d.total + " total");
      document.getElementById("d2-body").innerHTML = decisionRows(d.rows || [], true, true);
      renderPager((d.rows || []).length);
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
        html += '<div class="section-head"><h2>Candidates</h2><span class="hint">priority order</span></div>' + '<div class="table-wrap"><table class="table"><thead><tr><th>#</th><th>Release</th><th class="num">Priority</th><th>Action</th><th>Side</th><th>Entry</th><th>SL</th><th>TP</th><th>Suppressed</th></tr></thead><tbody>' + (d.candidates || []).map(function (c, i) { var dd = c.decision || {}; var oi = dd.order_intent || {}; return '<tr><td>' + (i + 1) + '</td><td class="mono">' + esc(c.release) + '</td><td class="num">' + esc(c.priority == null ? "—" : c.priority) + '</td><td>' + actionBadge(dd.action || "hold") + '</td><td>' + esc(dd.side || "—") + '</td><td class="mono">' + fmt(oi.entry, 2) + '</td><td class="mono">' + fmt(oi.stop_loss, 2) + '</td><td class="mono">' + fmt(oi.take_profit, 2) + '</td><td>' + ((d.suppressed_by_priority || []).indexOf(c.release) >= 0 ? badge("by priority", "warn") : "") + '</td></tr>'; }).join("") + '</tbody></table></div>';
        html += '<div class="section-head"><h2>Outcome audit</h2></div>' + (audit ? '<div class="notice ' + (audit.exit_reason === "tp" ? "" : "warn") + '">' + outcomeBadge(audit.exit_reason) + ' <span class="mono">' + rowNum(audit.pnl_r) + 'R</span> · ' + esc(audit.basis || "") + (audit.counterfactual ? " · counterfactual" : "") + '</div>' : '<div class="empty">No resolved outcome audit for this decision yet.</div>');
        html += '<details class="fold" style="margin-top:12px"><summary>Debug / keys (collapsed — for log correlation)</summary><div class="small muted" style="margin:6px 0">Only for troubleshooting: copy the source key / decision key into Logs search or <code>scripts/log_query.py</code>; no API credentials. Collapsed by default so normal review stays clean.</div><pre class="raw">' + esc(JSON.stringify({symbol: sym, key: key, ts: d.ts, source_stage: d.source_stage, action: d.action, release: d.release, selected: sel, audit: audit ? {exit_reason: audit.exit_reason, pnl_r: audit.pnl_r, basis: audit.basis, counterfactual: audit.counterfactual} : null, source_payload: d.source_payload}, null, 2)) + '</pre></details>';
        box.innerHTML = html;
      } catch (e) { box.innerHTML = '<div class="notice warn">Load failed: ' + esc(e.message) + '</div>'; }
    }
    var onFilt = function () { offset = 0; load(); };
    document.getElementById("d2-symbol").onchange = onFilt; document.getElementById("d2-action").onchange = onFilt; document.getElementById("d2-refresh").onclick = load;
    await load();
  }

  async function initAudits() {
    var last = [];
    function renderAuditDetail(r) {
      var k = [["Outcome", outcomeBadge(r.exit_reason)], ["Net R", rowNum(r.pnl_r)], ["Gross R", rowNum(r.gross_r)], ["Fee R", rowNum(r.fee_r)], ["Symbol", r.symbol], ["Release", r.release || "—"], ["Priority", r.priority == null ? "—" : r.priority], ["Side", r.side || "—"], ["Entry", fmt(r.entry, 2)], ["Exit", fmt(r.exit, 2)], ["Bars held", r.bars_held == null ? "—" : r.bars_held], ["Fill wait", r.fill_wait_bars == null ? "—" : r.fill_wait_bars + " bars"], ["Decision TS", fmtTs(r.ts)], ["Exit TS", fmtTs(r.exit_ts)], ["Basis", r.basis || "—"], ["Counterfactual", r.counterfactual ? "true" : "false"], ["Execution ref", r.execution_ref == null ? "null (not actual)" : r.execution_ref], ["Actual", r.actual ? "true" : "false"], ["Mode", r.mode || "—"], ["Qty", r.qty == null ? "—" : fmt(r.qty, 4)], ["Owner", r.owner || "—"]];
      return '<div class="grid grid-4">' + k.map(function (x) { return '<div class="stat"><span class="label">' + esc(x[0]) + '</span><span class="value" style="font-size:13px">' + (typeof x[1] === "string" && x[1].indexOf("<span") === 0 ? x[1] : esc(x[1])) + '</span></div>'; }).join("") + '</div>' +
        '<div class="notice" style="margin-top:14px">Selected-decision counterfactual outcome; not an executed trade. Actual execution audit will add <code>execution_ref</code> / owner / fill.</div>' +
        '<details class="fold" style="margin-top:10px"><summary>Debug / keys</summary><pre class="raw">' + esc(JSON.stringify({key: r.key, source_key: r.source_key, source_stage: r.source_stage, deadline_ms: r.deadline_ms}, null, 2)) + '</pre></details>';
    }
    async function load() {
      var sym = document.getElementById("a2-symbol").value; var out = document.getElementById("a2-outcome").value;
      var bas = document.getElementById("a2-basis").value;
      var q = "?basis=" + encodeURIComponent(bas) + (sym ? "&symbol=" + encodeURIComponent(sym) : "") + (out ? "&outcome=" + encodeURIComponent(out) : "");
      var d = await api("/api/step4/audits" + q); last = d.rows || [];
      var sel = document.getElementById("a2-symbol"); if (sel.options.length <= 1) (d.symbols || []).forEach(function (s) { var o = document.createElement("option"); o.value = s; o.textContent = s; sel.appendChild(o); });
      document.getElementById("a2-body").innerHTML = auditRows(last);
      document.querySelectorAll("#a2-body tr[data-audit]").forEach(function (tr) { tr.onclick = function () { var r = last.filter(function (x) { return x.key === tr.getAttribute("data-audit"); })[0]; if (r) document.getElementById("a2-detail").innerHTML = renderAuditDetail(r); }; });
    }
    document.getElementById("a2-symbol").onchange = load; document.getElementById("a2-outcome").onchange = load; document.getElementById("a2-basis").onchange = load; document.getElementById("a2-refresh").onclick = load;
    document.getElementById("a2-run").onclick = async function () {
      var sym = document.getElementById("a2-symbol").value || "BTCUSDT"; var note = document.getElementById("a2-note"); note.textContent = "running audit…";
      try { var r = await api("/api/step4/audits/run?symbol=" + encodeURIComponent(sym), {method: "POST"}); note.textContent = "audit " + sym + ": resolved=" + r.resolved + " written=" + r.written + " open=" + r.open + " pending=" + r.pending; await load(); } catch (e) { note.textContent = "audit failed: " + e.message; }
    };
    await load();
  }

  async function initPerformance() {
    function drawEquity(eq) {
      var svg = document.getElementById("p2-equity"); var W = 900, H = 260, L = 48, R = 14, T = 12, B = 28;
      if (!eq || eq.length < 1) { svg.innerHTML = '<text x="20" y="40" fill="#7f90a8" font-size="12">Not enough resolved audits</text>'; return; }
      eq = [{i: 0, r: 0}].concat(eq);
      var rs = eq.map(function (p) { return p.r; }); var mn = Math.min(0, Math.min.apply(null, rs)); var mx = Math.max(0, Math.max.apply(null, rs)); var span = (mx - mn) || 1;
      function X(i) { return L + i * (W - L - R) / (eq.length - 1); }
      function Y(v) { return T + (mx - v) / span * (H - T - B); }
      var pts = eq.map(function (p, i) { return X(i).toFixed(1) + "," + Y(p.r).toFixed(1); }).join(" ");
      var ticks = [mx, (mx + mn) / 2, mn]; var grid = ticks.map(function (v) { return '<line x1="' + L + '" y1="' + Y(v).toFixed(1) + '" x2="' + (W - R) + '" y2="' + Y(v).toFixed(1) + '" stroke="#233043" stroke-dasharray="3 4"/><text x="' + (L - 8) + '" y="' + (Y(v) + 4).toFixed(1) + '" text-anchor="end" fill="#7f90a8" font-size="10">' + (v >= 0 ? "+" : "") + v.toFixed(2) + 'R</text>'; }).join("");
      svg.setAttribute("preserveAspectRatio", "xMidYMid meet");
      svg.innerHTML = grid + '<line x1="' + L + '" y1="' + Y(0).toFixed(1) + '" x2="' + (W - R) + '" y2="' + Y(0).toFixed(1) + '" stroke="#324258"/>' +
        '<polyline fill="none" stroke="#d4a348" stroke-width="2" stroke-linejoin="round" points="' + pts + '"/>' +
        '<circle cx="' + X(eq.length - 1).toFixed(1) + '" cy="' + Y(rs[rs.length - 1]).toFixed(1) + '" r="3.5" fill="#d4a348"/>' +
        '<text x="' + L + '" y="' + (H - 8) + '" fill="#7f90a8" font-size="10">start</text><text x="' + (W - R) + '" y="' + (H - 8) + '" text-anchor="end" fill="#7f90a8" font-size="10">latest</text>';
    }
    async function load() {
      var sym = document.getElementById("p2-symbol").value; var bas = document.getElementById("p2-basis").value;
      var d = await api("/api/step4/performance?basis=" + encodeURIComponent(bas) + (sym ? "&symbol=" + encodeURIComponent(sym) : ""));
      var bb = document.getElementById("p2-basis-badge"); if (bb) { bb.textContent = "source: " + (d.basis_label || bas); bb.className = "badge " + (bas === "actual" ? "bull" : bas === "all" ? "neutral" : "warn"); }
      var sel = document.getElementById("p2-symbol");
      if (sel.options.length <= 1) (["BTCUSDT", "XAUTUSDT"]).forEach(function (s) { var o = document.createElement("option"); o.value = s; o.textContent = s; sel.appendChild(o); });
      var k = [["Resolved n", d.n], ["Net R", rowNum(d.net_r)], ["PF", fmt(d.pf)], ["Worst R", rowNum(d.worst_r)], ["Avg R", rowNum(d.avg_r)], ["Max DD", fmt(d.max_dd_r)], ["Win", d.win_rate == null ? "—" : (d.win_rate * 100).toFixed(1) + "%"], ["Fee R", fmt(d.fee_r)]];
      document.getElementById("p2-kpis").innerHTML = k.map(function (x) { return '<section class="card"><div class="stat"><span class="label">' + esc(x[0]) + '</span><span class="value mono" style="font-size:16px">' + esc(x[1]) + '</span></div></section>'; }).join("");
      drawEquity(d.equity || []);
      document.getElementById("p2-release").innerHTML = tableRows(Object.keys(d.by_release || {}).map(function (k) { return Object.assign({name: k}, d.by_release[k]); }));
      var g = Object.keys(d.by_outcome || {}).map(function (k) { return Object.assign({name: "Outcome · " + k.toUpperCase()}, d.by_outcome[k]); }).concat(Object.keys(d.by_side || {}).map(function (k) { return Object.assign({name: "Side · " + k}, d.by_side[k]); }));
      document.getElementById("p2-groups").innerHTML = tableRows(g);
      document.getElementById("p2-trades").innerHTML = (d.trades || []).map(function (r) { return '<tr><td class="mono" data-label="Time">' + esc(fmtTs(r.exit_ts || r.ts)) + '</td><td class="mono" data-label="Symbol">' + esc(r.symbol) + '</td><td class="mono" data-label="Release">' + esc(r.release || "—") + '</td><td data-label="Side">' + sideBadge(r.side) + '</td><td data-label="Outcome">' + outcomeBadge(r.exit_reason) + '</td><td class="num mono" data-label="R">' + rowNum(r.pnl_r) + '</td><td data-label="Basis">' + (r.actual ? badge("ACTUAL (paper)", "bull") : badge("selected / counterfactual", "warn")) + '</td></tr>'; }).join("") || '<tr><td colspan="7" class="muted">No resolved audits</td></tr>';
    }
    document.getElementById("p2-symbol").onchange = load; document.getElementById("p2-basis").onchange = load; document.getElementById("p2-refresh").onclick = load;
    await load();
  }

  async function initData() {
    var d = await api("/api/step4/data");
    var p = d.profile || {};
    document.getElementById("data2-profile").innerHTML = [["Profile", p.id], ["Micro / macro", (p.micro || "—") + " / " + (p.macro || "—")], ["Decision grid", (p.decision_interval_minutes || "—") + " min · micro " + (p.micro || "—")], ["Outcome audit timeout", (p.audit_timeout_macro_bars == null ? "—" : p.audit_timeout_macro_bars + " macro bars (~" + p.audit_timeout_macro_bars + "h)")]].map(function (x) { return '<section class="card"><div class="stat"><span class="label">' + esc(x[0]) + '</span><span class="value" style="font-size:16px">' + esc(x[1]) + '</span></div></section>'; }).join("");
    document.getElementById("data2-bindings").innerHTML = bindingsHtml(d.bindings || {});
    var rows = Object.keys(d.symbols || {}).map(function (s) { var x = d.symbols[s] || {}; var c = x.decisions || {}; return '<tr><td class="mono" data-label="Symbol">' + esc(s) + '</td><td class="num" data-label="Market observations">' + esc(x.observations) + '</td><td class="mono small" data-label="Coverage from">' + esc(fmtFileTs(x.first)) + '</td><td class="mono small" data-label="Coverage to">' + esc(fmtFileTs(x.last)) + '</td><td class="num" data-label="LLM reads">' + esc(x.reads) + '</td><td class="num" data-label="Portfolio decisions">' + esc(c.portfolio_decision || 0) + '</td><td class="num" data-label="Strategy decisions">' + esc(c.strategy_decision || 0) + '</td><td class="num" data-label="Outcome audits (research)">' + esc(c.portfolio_outcome_audit || 0) + '</td><td class="num" data-label="Actual audits (executed)">' + esc(c.execution_outcome_audit || 0) + '</td><td class="num" data-label="Ledger closed">' + esc((x.ledger || {}).closed || 0) + '</td></tr>'; }).join("");
    document.getElementById("data2-symbols").innerHTML = rows;
    var warns = ["LLM observation reads are disabled in canonical data (read_mode=none; reads=0; 0 LLM). Old 180d read experiment is archived under research/step4/archive/step3_reads_180d/.",
      "Research outcome audits are selected-decision counterfactuals (independent selected; no busy/owner); actual execution audits are basis=executed_order and separate. Never add/mix the two bases.",
      "Canonical 30m grid: observations are full history, but strategy decisions/outcome audits are materialized only for requested windows (current 30d research window: 1438 BTC / 1437 XAUT decisions). Missing older counts means \"not materialized\", not a data error.",
      "15m research grid is a separate root data_15m (pilot only); not shown here and not live-enabled. Live defaults to 30m.",
      "Legacy dashboard (old Live / Run / Evolution / legacy audit) is not the source of truth; these pages read current strategy/execution artifacts only.",
      "Actual audits (executed) may lag ledger closed while an exit is open/being reconciled; live fills/exits/actuals appear after cycles run."];
    document.getElementById("data2-warnings").innerHTML = '<ul style="margin:6px 0 0 18px">' + warns.map(function (w) { return '<li class="small muted" style="margin:4px 0">' + esc(w) + '</li>'; }).join("") + '</ul>';
  }

  async function initLive() {
    function val(id) { var x = (document.getElementById(id).value || "").trim(); return x === "" ? null : Number(x); }
    function currentSymbol() { return document.getElementById("live-symbol").value; }
    function currentCap() { return val("live-cap"); }
    function renderPreflight(d) {
      var box = document.getElementById("live2-preflight");
      if (!d) { box.innerHTML = ""; return; }
      if (d.ok === false && d.reason === "no_selected_decision") { box.innerHTML = '<div class="notice warn">No selected decision (ENTER) for this symbol.</div>'; return; }
      if (d.ok === false && d.reason === "equity_unavailable") { box.innerHTML = '<div class="notice warn"><b>Equity unavailable</b> — realtime Binance account equity could not be read; no new entries should be opened. ' + esc(d.error || "") + '</div>'; return; }
      if (!d.ok) { box.innerHTML = '<div class="notice warn"><b>SKIP — ' + esc(d.reason || "not executable") + '</b><br>risk base ' + esc(d.risk_base_source || "") + ' $' + esc(fmt(d.risk_base_usdt, 2)) + ' · risk ' + esc(d.risk_pct_effective) + '% = $' + esc(fmt(d.risk_usdt, 2)) + ' · qty ' + esc(fmt(d.qty, 6)) + ' < min qty ' + esc(d.min_order_qty) + (d.equity_source === "preview_default_1000" ? '<br><b>LIVE DISABLED:</b> preview uses a placeholder $1000 — NOT your Binance account equity.' : '') + '</div>'; return; }
      var eqLabel = d.equity_source === "binance" ? "Binance realtime" : d.equity_source === "preview_default_1000" ? "preview $1000 (LIVE disabled — NOT account)" : d.equity_source === "cap" ? "cap override" : String(d.equity_source || "input");
      var rows = [["Risk base", esc(d.risk_base_source) + " · $" + fmt(d.risk_base_usdt, 2) + " (" + esc(eqLabel) + ")"], ["Risk %", fmt(d.risk_pct_effective, 3) + "% = $" + fmt(d.risk_usdt, 2)], ["Qty", fmt(d.qty, 6)], ["Notional", "$" + fmt(d.notional_usdt, 2)], ["Min qty", esc(d.min_order_qty)], ["Entry / SL / TP", fmt(d.entry_ref, 2) + " / " + fmt(d.stop_loss, 2) + " / " + fmt(d.take_profit, 2)], ["Decision", esc(d.release || "") + " · " + esc(String(d.decision_ref || "").slice(0, 12))]];
      box.innerHTML = '<div class="notice"><b>SIZE PREVIEW — executable sizing.</b> ' + (d.current_action && d.current_action !== "enter" ? '<span class="badge warn">current latest = HOLD; preview uses latest ENTER</span> ' : '') + (d.equity_source === "preview_default_1000" ? '<div class="notice warn" style="margin-top:6px">LIVE DISABLED: preview uses a placeholder $1000 — NOT your Binance account equity. Enable real live to read realtime equity.</div>' : '') + '<div class="grid grid-4" style="margin-top:8px">' + rows.map(function (x) { return '<div class="stat"><span class="label">' + esc(x[0]) + '</span><span class="value" style="font-size:12px">' + x[1] + '</span></div>'; }).join("") + '</div>' + (d.exchange_min_notional_checked === false ? '<div class="small muted" style="margin-top:6px">Optional sizing preview only: exchange minNotional / position / OCO are NOT fully checked here; no order is placed.</div>' : '') + '</div>';
    }
    async function fetchEquity() {
      var sym = currentSymbol(); var el = document.getElementById("live-equity"); if (!el) return;
      try {
        var d = await api("/api/step4/live/equity?symbol=" + encodeURIComponent(sym));
        if (d && d.ok && d.equity_usdt > 0) { el.value = Number(d.equity_usdt).toFixed(2); return; }
        el.value = "—";
      } catch (e) {
        // fallback for an older running server without /live/equity: use no-cap preflight (still read-only)
        try {
          var p = await api("/api/step4/live/preflight?symbol=" + encodeURIComponent(sym));
          if (p && p.risk_base_source === "equity" && p.equity_source !== "preview_default_1000" && p.risk_base_usdt > 0) {
            el.value = Number(p.risk_base_usdt).toFixed(2);
          }
        } catch (e2) { /* keep — */ }
      }
    }
    var previewTimer = null;
    async function preflight() {
      var sym = currentSymbol(); var risk = val("live-risk"); var cap = currentCap();
      try {
        var d = await api("/api/step4/live/preflight?symbol=" + encodeURIComponent(sym) + (risk != null ? "&risk_pct=" + risk : "") + (cap != null ? "&cap_usdt=" + cap : ""));
        if (d && d.equity_source === "binance" && d.risk_base_usdt != null) {
          var eq = document.getElementById("live-equity"); if (eq) eq.value = Number(d.risk_base_usdt).toFixed(2);
        }
        renderPreflight(d);
      } catch (e) { document.getElementById("live2-preflight").innerHTML = '<div class="notice warn">Size preview failed: ' + esc(e.message) + '</div>'; }
    }
    function schedulePreview() {
      clearTimeout(previewTimer);
      previewTimer = setTimeout(function () { fetchEquity(); preflight(); }, 250);
    }
    function renderSessions(d) {
      var sessions = d.sessions || {}; var syms = d.symbols || [];
      if (!syms.length) { document.getElementById("live2-sessions").innerHTML = '<div class="card"><div class="empty">No symbols.</div></div>'; return; }
      document.getElementById("live2-sessions").innerHTML = syms.map(function (s) {
        var x = sessions[s] || {}; var p = x.position;
        var state = p ? '<span class="badge ' + (p.side === "LONG" ? "bull" : "bear") + '">' + esc(p.side) + ' ' + fmt(p.qty, 4) + ' @ ' + fmt(p.entry, 2) + '</span>' : '<span class="badge neutral">flat</span>';
        var run = x.running ? badge("RUNNING", "bull") : badge("stopped", "neutral");
        return '<section class="card" style="margin-bottom:12px"><div class="row wrap" style="margin-bottom:10px"><h3 class="mono" style="font-size:14px">' + esc(s) + '</h3>' + run + state + (x.owner ? badge("owner " + x.owner, "warn") : '') + (x.pending ? badge("pending " + x.pending, "warn") : '') + '</div>' +
          '<div class="grid grid-4"><div class="stat"><span class="label">Equity USDT</span><span class="value" style="font-size:18px">' + esc(x.equity_usdt == null ? "—" : "$" + fmt(x.equity_usdt, 2)) + '</span></div><div class="stat"><span class="label">Cycles</span><span class="value" style="font-size:18px">' + esc(x.cycles || 0) + '</span></div><div class="stat"><span class="label">Last cycle</span><span class="value mono" style="font-size:12px">' + esc(x.last_cycle_ts ? fmtTs(x.last_cycle_ts) : "—") + '</span></div><div class="stat"><span class="label">Closed</span><span class="value" style="font-size:18px">' + esc(x.ledger_closed || 0) + '</span></div></div>' +
          (x.last_error ? '<div class="notice warn" style="margin-top:10px">last_error: ' + esc(x.last_error) + '</div>' : '') +
          (x.run_id ? '<div class="small muted mono" style="margin-top:8px">run_id ' + esc(x.run_id) + '</div>' : '') +
          '</section>';
      }).join("");
    }
    async function load() {
      var d = await api("/api/step4/live");
      var enabled = !!d.live_enabled;
      document.getElementById("v2-banner").innerHTML = '<div class="notice ' + (enabled ? 'warn' : '') + '"><b>' + (enabled ? "LIVE ENABLED" : "LIVE DISABLED") + '</b> · real-money Spot Margin Cross · ' + esc(d.message || "") + '</div>';
      var eq = document.getElementById("live-equity"); if (eq) { var sessions = d.sessions || {}; var s = sessions[currentSymbol()] || {}; eq.value = s.equity_usdt ? Number(s.equity_usdt).toFixed(2) : "—"; }
      var start = document.getElementById("live-start"), stop = document.getElementById("live-stop");
      if (start) start.disabled = !enabled; if (stop) stop.disabled = false;
      renderSessions(d);
      document.getElementById("live2-bindings").innerHTML = bindingsHtml(d.bindings || {});
      try { var a = await api("/api/step4/audits?basis=actual&limit=8"); document.getElementById("live2-actual").innerHTML = (a.rows || []).map(function (r) { return '<tr><td class="mono" data-label="Time">' + esc(fmtTs(r.exit_ts || r.ts)) + '</td><td class="mono" data-label="Symbol">' + esc(r.symbol) + '</td><td class="mono" data-label="Release">' + esc(r.release || "—") + '</td><td data-label="Side">' + sideBadge(r.side) + '</td><td data-label="Outcome">' + outcomeBadge(r.exit_reason) + '</td><td class="num mono" data-label="R">' + rowNum(r.pnl_r) + '</td><td data-label="Basis">' + badge(r.actual ? "ACTUAL (live)" : (r.basis || "—"), r.actual ? "bull" : "neutral") + '</td></tr>'; }).join("") || '<tr><td colspan="7" class="muted">No actual audits yet.</td></tr>'; } catch (e) { /* keep */ }
    }
    var eqBtn = document.getElementById("live-equity-refresh");
    if (eqBtn) eqBtn.onclick = function () { fetchEquity().then(preflight); };
    var oldPreflight = document.getElementById("live-preflight"); if (oldPreflight) oldPreflight.style.display = "none";
    document.getElementById("live-symbol").onchange = function () { load(); fetchEquity(); preflight(); };
    ["live-risk", "live-cap"].forEach(function (id) { var el = document.getElementById(id); if (el) el.oninput = schedulePreview; });
    document.getElementById("live-start").onclick = async function () {
      var sym = currentSymbol(); var risk = val("live-risk"); var cap = currentCap();
      if (!window.confirm("START REAL-MONEY LIVE for " + sym + "?\nBinance Spot Margin Cross; cap " + (cap == null ? "none (risk base = realtime equity)" : "$" + cap) + "; risk " + (risk == null ? "0.5" : risk) + "% of risk base; no daily-loss halt.\nReal orders will be sent by the live loop after you confirm.")) return;
      this.disabled = true;
      try { await api("/api/step4/live/start?symbol=" + encodeURIComponent(sym) + (risk != null ? "&risk_pct=" + risk : "") + (cap != null ? "&cap_usdt=" + cap : ""), {method: "POST"}); await load(); } catch (e) { alert("Start failed: " + e.message); } finally { this.disabled = false; }
    };
    document.getElementById("live-stop").onclick = async function () {
      var sym = currentSymbol();
      if (!window.confirm("Stop live loop for " + sym + "?\nExisting positions are NOT auto-closed; SL/TP/OCO remain.")) return;
      try { await api("/api/step4/live/stop?symbol=" + encodeURIComponent(sym), {method: "POST"}); await load(); } catch (e) { alert("Stop failed: " + e.message); }
    };
    await load(); await fetchEquity(); await preflight();
  }

  async function initLogs() {
    var autoTimer = null, activeComp = "", page = 0, pageSize = 100, qTimer = null;
    var fbox = document.querySelector(".filters");
    if (fbox) fbox.classList.add("lg-filters");   // backward compatible with cached old template
    function parseLog(rec) {
      var s = rec.ts || rec.time || ""; var t = Date.parse(s); return isNaN(t) ? 0 : t;
    }
    function levelBadge(l) { return l === "error" ? badge("ERROR", "bear") : l === "warn" ? badge("WARN", "warn") : badge("INFO", "neutral"); }
    function filterRows(all, win, symSel) {
      var now = Date.now(); var lvl = document.getElementById("lg-level").value;
      var sym = symSel.value; var q = (document.getElementById("lg-q").value || "").toLowerCase();
      return all.filter(function (r) {
        if (parseLog(r) < now - win) return false;
        if (activeComp && r.component !== activeComp) return false;
        if (lvl === "warn+" && !(r.level === "warn" || r.level === "error")) return false;
        if (lvl && lvl !== "warn+" && r.level !== lvl) return false;
        if (sym && String(r.symbol || "").toUpperCase() !== sym) return false;
        if (q && JSON.stringify(r).toLowerCase().indexOf(q) < 0) return false;
        return true;
      });
    }
    function renderPager(total) {
      var pager = document.getElementById("lg-pager");
      if (!pager) {
        var body = document.getElementById("lg-body");
        var card = document.getElementById("lg-table-card") || (body && body.closest ? body.closest(".card") : null);
        if (card) { pager = document.createElement("div"); pager.id = "lg-pager"; pager.className = "pager"; card.appendChild(pager); }
      }
      if (!pager) return;
      var pages = Math.max(1, Math.ceil(total / pageSize));
      if (page >= pages) page = pages - 1;
      if (page < 0) page = 0;
      var from = total ? page * pageSize + 1 : 0, to = Math.min(total, (page + 1) * pageSize);
      pager.innerHTML = '<button class="btn sm" id="lg-first"' + (page <= 0 ? ' disabled' : '') + '>« First</button>' +
        '<button class="btn sm" id="lg-prev"' + (page <= 0 ? ' disabled' : '') + '>← Prev</button>' +
        '<span class="small muted" id="lg-range">' + (total ? from + '–' + to + ' / ' + total : '0 / 0') + ' · page ' + (page + 1) + ' / ' + pages + '</span>' +
        '<button class="btn sm" id="lg-next"' + (page + 1 >= pages ? ' disabled' : '') + '>Next →</button>' +
        '<button class="btn sm" id="lg-last"' + (page + 1 >= pages ? ' disabled' : '') + '>Last »</button>' +
        '<span class="spacer"></span><label class="small muted" for="lg-pagesize">Per page</label>' +
        '<select class="input" id="lg-pagesize" aria-label="Rows per page"><option value="50"' + (pageSize === 50 ? ' selected' : '') + '>50</option><option value="100"' + (pageSize === 100 ? ' selected' : '') + '>100</option><option value="250"' + (pageSize === 250 ? ' selected' : '') + '>250</option></select>' +
        '<span class="small muted">latest first</span>';
      document.getElementById("lg-first").onclick = function () { page = 0; load(); };
      document.getElementById("lg-prev").onclick = function () { page = Math.max(0, page - 1); load(); };
      document.getElementById("lg-next").onclick = function () { page += 1; load(); };
      document.getElementById("lg-last").onclick = function () { page = pages - 1; load(); };
      document.getElementById("lg-pagesize").onchange = function (e) { pageSize = Number(e.target.value || 100); page = 0; load(); };
    }
    async function load() {
      var d = await api("/api/logs?limit=5000&window=1440");
      var all = d.logs || []; var win = Number(document.getElementById("lg-window").value || 1440) * 60000;
      var now = Date.now();
      var inWin = all.filter(function (r) { return parseLog(r) >= now - win; });
      var symbols = {}; inWin.forEach(function (r) { if (r.symbol) symbols[String(r.symbol).toUpperCase()] = 1; });
      var symSel = document.getElementById("lg-symbol");
      if (symSel.options.length <= 1) Object.keys(symbols).forEach(function (s) { var o = document.createElement("option"); o.value = s; o.textContent = s; symSel.appendChild(o); });
      var comps = {}; inWin.forEach(function (r) { comps[r.component || "—"] = (comps[r.component || "—"] || 0) + 1; });
      var chips = document.getElementById("lg-chips");
      chips.innerHTML = '<button class="chip" data-comp="">全部 ' + inWin.length + '</button>' + Object.keys(comps).sort().map(function (c) { return '<button class="chip' + (activeComp === c ? " on" : "") + '" data-comp="' + esc(c) + '">' + esc(c) + ' ' + comps[c] + '</button>'; }).join("");
      chips.querySelectorAll("button[data-comp]").forEach(function (b) { b.onclick = function () { activeComp = b.getAttribute("data-comp") || ""; page = 0; load(); }; });
      var rows = filterRows(all, win, symSel);
      var errs = inWin.filter(function (r) { return r.level === "error"; }).length; var warns = inWin.filter(function (r) { return r.level === "warn"; }).length;
      var last = inWin.length ? inWin[0].ts : "—";
      var k = [["Events in window", inWin.length], ["Errors", errs], ["Warnings", warns], ["Last event", last && last !== "—" ? fmtTs(Date.parse(last)) : "—"]];
      document.getElementById("lg-kpis").innerHTML = k.map(function (x) { return '<section class="card"><div class="stat"><span class="label">' + esc(x[0]) + '</span><span class="value mono" style="font-size:16px">' + esc(x[1]) + '</span></div></section>'; }).join("");
      var pages = Math.max(1, Math.ceil(rows.length / pageSize));
      if (page >= pages) page = pages - 1;
      if (page < 0) page = 0;
      var paged = rows.slice(page * pageSize, (page + 1) * pageSize);
      var from = rows.length ? page * pageSize + 1 : 0, to = Math.min(rows.length, (page + 1) * pageSize);
      document.getElementById("lg-count").textContent = rows.length + " events" + (activeComp ? " · " + activeComp : "") + (rows.length ? " · showing " + from + "–" + to : "");
      function logMsg(r) {
        if (r.message) return String(r.message);
        if (r.error) return String(r.error);
        if (r.detail) return String(r.detail);
        var skip = {ts: 1, time: 1, level: 1, component: 1, symbol: 1, event: 1};
        return Object.keys(r).filter(function (k) { return !skip[k] && r[k] != null && r[k] !== ""; }).map(function (k) {
          var v = r[k]; if (typeof v === "object") v = JSON.stringify(v);
          return k + "=" + v;
        }).join(" · ");
      }
      document.getElementById("lg-body").innerHTML = paged.length ? paged.map(function (r) {
        var flow = r.flow_id || r.run_id || r.request_id || "—";
        return '<tr><td class="mono" data-label="Time">' + esc(fmtTs(parseLog(r))) + '</td><td data-label="Level">' + levelBadge(r.level) + '</td><td data-label="Component"><span class="badge neutral">' + esc(r.component || "—") + '</span></td><td class="mono" data-label="Symbol">' + esc(r.symbol || "—") + '</td><td data-label="Event">' + esc(r.event || "—") + '</td><td class="mono small" data-label="Flow / Run">' + esc(flow) + '</td><td data-label="Message" style="white-space:normal;line-height:1.5">' + esc(logMsg(r)).slice(0, 420) + '</td></tr>';
      }).join("") : '<tr><td colspan="7" class="muted" style="padding:24px;text-align:center">No events in this window/filter.</td></tr>';
      renderPager(rows.length);
      var auto = document.getElementById("lg-auto");
      if (auto && auto.checked && !autoTimer) autoTimer = setInterval(load, 10000);
      if (auto && !auto.checked && autoTimer) { clearInterval(autoTimer); autoTimer = null; }
    }
    document.getElementById("lg-refresh").onclick = load;
    function resetAndLoad() { page = 0; load(); }
    ["lg-window", "lg-level", "lg-symbol"].forEach(function (id) { document.getElementById(id).onchange = resetAndLoad; });
    document.getElementById("lg-q").oninput = function () { page = 0; clearTimeout(qTimer); qTimer = setTimeout(load, 180); };
    document.getElementById("lg-auto").onchange = function () { if (document.getElementById("lg-auto").checked) load(); else load(); };
    await load();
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
      else if (p === "/logs") initLogs();
    } catch (e) { console.error(e); }
  });
})();
