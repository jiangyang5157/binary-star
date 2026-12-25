/* Dashboard v2 — read-only overview/decisions/audits/performance/data/logs + per-symbol Live. */
(function () {
  "use strict";
  function reportClientError(payload) {
    try {
      fetch("/api/client-error", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(payload)}).catch(function () {});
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
  function isLlmLive(row) {
    if (!row) return false;
    var ll = row.llm || {};
    var kind = String((ll.transport && ll.transport.kind) || "");
    return !!(ll.is_live_loop || kind.indexOf("live_loop") === 0 || row.release === "llm_live_loop");
  }
  function sourceBadge(stage, row) {
    if (stage === "portfolio_decision") return badge("portfolio", "neutral");
    if (stage === "strategy_decision") return badge("strategy", "neutral");
    if (stage === "llm_strategy_run") return isLlmLive(row) ? badge("LLM live", "bull") : badge("LLM single-run", "gold");
    return badge(stage || "—", "neutral");
  }
  function outcomeBadge(o) {
    o = String(o || "").toLowerCase();
    return o === "tp" ? badge("TP", "bull")
      : o === "be" ? badge("BE", "teal")
      : o === "sl" ? badge("SL", "bear")
      : o === "manual" ? badge("MANUAL", "gold")
      : o === "timeout" ? badge("TIMEOUT", "warn")
      : badge(o || "—", "neutral");
  }
  function actualBadge(r) {
    if (!r || !r.actual) {
      if (r && r.basis === "llm_counterfactual") {
        var tk = (r.transport && r.transport.kind) ? String(r.transport.kind) : "";
        var tag = tk === "live_loop" ? "LLM audit (loop)" : (tk ? "LLM audit (" + tk + ")" : "LLM audit");
        return badge(tag, "gold");
      }
      return r && r.counterfactual ? badge("legacy counterfactual", "warn") : badge((r && r.basis) || "—", "neutral");
    }
    var m = r.mode ? String(r.mode).toLowerCase() : "";
    return badge("ACTUAL" + (m ? " (" + m + ")" : ""), "bull");
  }
  function api(url, opts) {
    return fetch(url, Object.assign({headers: {Accept: "application/json"}}, opts || {})).then(function (r) {
      return r.text().then(function (txt) {
        var body = null;
        if (txt) {
          try { body = JSON.parse(txt); } catch (e) { body = null; }
        }
        if (!r.ok) {
          var detail = (body && typeof body === "object" && body.detail) ? body.detail : (txt ? txt.slice(0, 240) : ("HTTP " + r.status));
          throw new Error(detail);
        }
        if (body == null) throw new Error("Invalid JSON response (HTTP " + r.status + ")");
        return body;
      });
    });
  }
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
      return '<tr' + (clickable ? ' data-dec="' + esc(r.symbol + "|" + r.key) + '" style="cursor:pointer"' : '') + '><td class="mono" data-label="Time">' + esc(fmtTs(r.ts)) + '</td><td class="mono" data-label="Symbol">' + esc(r.symbol) + '</td>' + (withSource ? '<td data-label="Source">' + sourceBadge(r.source_stage, r) + '</td>' : '') + '<td class="mono" data-label="Release">' + esc(r.release || "—") + '</td><td class="num" data-label="Priority">' + esc(r.priority == null ? "—" : r.priority) + '</td><td data-label="Side">' + sideBadge(r.side) + '</td><td data-label="Action">' + (r.source_stage === "llm_strategy_run" && r.source_action ? badge(r.source_action, r.action === "enter" ? "gold" : "neutral") : actionBadge(r.action)) + '</td><td class="small muted" data-label="Suppressed">' + esc((r.suppressed_by_priority || []).join(", ") || "—") + '</td><td data-label="Outcome">' + out + '</td></tr>';
    }).join("");
  }
  function decisionTable(rows, clickable, withSource) {
    if (!rows || !rows.length) return '<div class="empty">No decisions yet. Generate strategy decisions first.</div>';
    return '<table class="table"><thead><tr><th>Time</th><th>Symbol</th>' + (withSource ? '<th>Source</th>' : '') + '<th>Release</th><th class="num">Priority</th><th>Side</th><th>Action</th><th>Suppressed</th><th>Outcome</th></tr></thead><tbody>' + decisionRows(rows, clickable, withSource) + '</tbody></table>';
  }
  function auditRows(rows) {
    if (!rows || !rows.length) return '<tr><td colspan="10" class="muted" style="padding:24px;text-align:center">No resolved outcome audits yet. Click "Run LLM Audit" to evaluate persisted LLM runs, or wait for closed live/paper trades.</td></tr>';
    return rows.map(function (r) {
      var osTag = r.partial_done ? ' <span class="badge teal" title="One-Shot partial TP triggered">1S</span>' : '';
      var ot = r.order_type ? badge(String(r.order_type).toUpperCase(), "neutral") : '<span class="muted">—</span>';
      var srcLbl = r.strategy || r.release || "—";
      return '<tr data-audit="' + esc(r.key || "") + '" style="cursor:pointer"><td class="mono" data-label="Decision TS">' + esc(fmtTs(r.ts)) + '</td><td class="mono" data-label="Exit TS">' + esc(fmtTs(r.exit_ts)) + '</td><td class="mono" data-label="Symbol">' + esc(r.symbol) + '</td><td class="mono small" data-label="Source / Model">' + esc(srcLbl) + '</td><td data-label="Order">' + ot + '</td><td data-label="Side">' + sideBadge(r.side) + '</td><td data-label="Outcome">' + outcomeBadge(r.exit_reason) + osTag + '</td><td class="num mono" data-label="R">' + rowNum(r.pnl_r) + '</td><td data-label="Basis">' + actualBadge(r) + '</td><td class="num" data-label="Bars">' + esc(r.bars_held == null ? "—" : r.bars_held) + '</td></tr>';
    }).join("");
  }
  function auditTable(rows) {
    if (!rows || !rows.length) return '<div class="empty">No resolved outcome audits yet.</div>';
    return '<table class="table"><thead><tr><th>Decision TS</th><th>Exit TS</th><th>Symbol</th><th>Source / Model</th><th>Order</th><th>Side</th><th>Outcome</th><th class="num">R</th><th>Basis</th><th class="num">Bars</th></tr></thead><tbody>' + auditRows(rows) + '</tbody></table>';
  }
  function tableRows(rows) { return rows && rows.length ? rows.map(function (r) { return '<tr><td class="mono" data-label="Name">' + esc(r.name || r.release || "—") + '</td><td class="num" data-label="n">' + esc(r.n) + '</td><td class="num" data-label="Net R">' + rowNum(r.net_r) + '</td><td class="num" data-label="Win">' + (r.win_rate == null ? "—" : (r.win_rate * 100).toFixed(1) + "%") + '</td></tr>'; }).join("") : '<tr><td colspan="4" class="muted">No data</td></tr>'; }

  async function initOverview() {
    try {
      var live = await api("/api/live");
      var running = Object.keys(live.sessions || {}).filter(function (s) { return (live.sessions[s] || {}).running; });
      var paperRunning = Object.keys(live.paper_sessions || {}).filter(function (s) { return (live.paper_sessions[s] || {}).running; });
      var liveMsg = live.available ? ("LIVE READY — real Start sends real orders" + (running.length ? " · running " + running.join(", ") : "") + (paperRunning.length ? " · paper " + paperRunning.join(", ") : "")) : "LIVE NOT CONFIGURED — Paper Live only";
      banner("v2-banner", "Research selected counterfactual + actual execution (executed_order, paper/live). " + liveMsg + ".", "warn");
      var data = await api("/api/overview"); var perf = await api("/api/performance?basis=llm");
      var perfA = await api("/api/performance?basis=actual");
      var dec = await api("/api/decisions?limit=6&action=enter"); var aud = await api("/api/audits?limit=6");
      if (!(dec.rows || []).length) dec = await api("/api/decisions?limit=6");
      document.getElementById("v2-bindings").innerHTML = bindingsHtml(data.bindings || {});
      var k = [["LLM audited", perf.n, "counterfactual"], ["LLM net R", rowNum(perf.net_r), "One-Shot 15m"], ["Profit factor", fmt(perf.pf), "PF"], ["Worst trade", rowNum(perf.worst_r), "R"]];
      document.getElementById("v2-kpis").innerHTML = k.map(function (x) { return '<section class="card"><div class="stat"><span class="label">' + esc(x[0]) + '</span><span class="value mono">' + esc(x[1]) + '</span><span class="meta">' + esc(x[2]) + '</span></div></section>'; }).join("");
      document.getElementById("v2-latest-decisions").innerHTML = decisionTable(dec.rows || [], true, true);
      document.getElementById("v2-latest-audits").innerHTML = auditTable(aud.rows || []);
      var ak = [["Actual closed", perfA.n], ["Actual net R", rowNum(perfA.net_r)], ["Actual PF", fmt(perfA.pf)], ["Actual worst", rowNum(perfA.worst_r)]];
      document.getElementById("v2-actual-kpis").innerHTML = ak.map(function (x) { return '<section class="card"><div class="stat"><span class="label">' + esc(x[0]) + '</span><span class="value mono">' + esc(x[1]) + '</span><span class="meta">executed_order · paper/live</span></div></section>'; }).join("");
      var aa = []; Object.keys(data.per_symbol || {}).forEach(function (s) { if (data.per_symbol[s].latest_actual) aa.push(data.per_symbol[s].latest_actual); });
      aa.sort(function (a, b) { return (b.exit_ts || b.ts) - (a.exit_ts || a.ts); });
      document.getElementById("v2-latest-actual").innerHTML = auditTable(aa);
      document.querySelectorAll("#v2-latest-decisions tr[data-dec]").forEach(function (tr) { tr.onclick = function () { location.href = "/decisions"; }; });
      document.querySelectorAll("#v2-latest-audits tr[data-audit], #v2-latest-actual tr[data-audit]").forEach(function (tr) { tr.onclick = function () { location.href = "/audits"; }; });
    } catch (e) { banner("v2-banner", "Load failed: " + e.message, "warn"); }
  }

    var EVIDENCE_LABELS = {
      "context.hour_open_utc": "Bar-open hour (UTC)",
      "context.hour_utc/open_time": "Bar-open hour (UTC)",
      "context.weekday_open_utc": "Weekday",
      "timeframes.micro.price.high": "Micro high",
      "timeframes.micro.price.low": "Micro low",
      "timeframes.micro.price.close": "Micro close",
      "levels.prior_day.vah": "Prior-day VAH",
      "levels.prior_day.val": "Prior-day VAL",
      "timeframes.macro.trend.ema.8": "Macro EMA8",
      "timeframes.macro.trend.ema.21": "Macro EMA21",
      "timeframes.macro.trend.ema.55": "Macro EMA55",
      "timeframes.macro.trend.alignment": "Macro alignment",
      "timeframes.micro.volatility.atr.value": "Micro ATR",
      "timeframes.micro.volatility.atr.percentile": "ATR percentile",
      "positioning.funding_rate.percentile_90e": "Funding percentile (90e)",
      "positioning.funding_rate.last": "Funding rate (last)"
    };
    function humanizeCode(x) {
      var t = String(x || "").replace(/_/g, " ").trim();
      return t ? t.charAt(0).toUpperCase() + t.slice(1) : "—";
    }
    function evidenceLabel(path) {
      if (EVIDENCE_LABELS[path]) return EVIDENCE_LABELS[path];
      var parts = String(path || "").split(".");
      return parts.slice(-2).join(" ").replace(/_/g, " ");
    }
    function keyEvidence(dd) {
      var ev = dd.evidence || []; var code = (dd.reason_codes || []).join(" ");
      var pats = [];
      if (/session/.test(code)) pats = [/hour|weekday|session/];
      else if (/funding/.test(code)) pats = [/funding|atr\.percentile/];
      else if (/vah|val|pdva|no_pdva/.test(code)) pats = [/(vah|val|high|low|close)/];
      else if (/atr/.test(code)) pats = [/atr/];
      else if (/trend|alignment|adx|bearish/.test(code)) pats = [/ema|alignment|adx/];
      var out = [];
      pats.forEach(function (p) { ev.forEach(function (e) { if (out.indexOf(e) < 0 && p.test(e.observation_path || "")) out.push(e); }); });
      if (!out.length) out = ev.slice(0, 4);
      return out.slice(0, 4);
    }
    function strategyChecks(cands) {
      if (!cands || !cands.length) return "";
      var blocks = cands.map(function (c) {
        var dd = c.decision || {}; var action = dd.action || "hold";
        var codes = (dd.reason_codes || []).map(function (x) { return '<span class="sc-code">' + esc(humanizeCode(x)) + '</span>'; }).join("");
        var ev = dd.evidence || []; var keys = keyEvidence(dd);
        var keyHtml = keys.map(function (e) { return '<span class="sc-key"><span class="sc-key-label">' + esc(evidenceLabel(e.observation_path)) + '</span><span class="sc-key-value">' + esc(e.note || "—") + '</span></span>'; }).join("");
        var evRows = ev.map(function (e) { return '<div class="sc-evidence-row"><span class="sc-evidence-label" title="' + esc(e.observation_path || "") + '">' + esc(evidenceLabel(e.observation_path)) + '</span><span class="sc-evidence-value">' + esc(e.note || "—") + '</span></div>'; }).join("");
        return '<article class="strategy-check ' + (action === "enter" ? "is-enter" : "is-hold") + '">' +
          '<div class="sc-head"><div class="sc-head-main">' + actionBadge(action) + '<span class="sc-release">' + esc(c.release || "") + '</span>' +
          (c.priority != null ? '<span class="sc-priority">P' + esc(c.priority) + '</span>' : '') + (dd.side && dd.side !== "none" ? ' ' + sideBadge(dd.side) : '') + '</div>' +
          (codes ? '<div class="sc-codes">' + codes + '</div>' : '') + '</div>' +
          '<div class="sc-why"><span class="sc-why-label">' + (action === "enter" ? "Why enter" : "Why hold") + '</span><span class="sc-reason">' + esc(dd.reason || "—") + '</span></div>' +
          (keyHtml ? '<div class="sc-key-readings"><span class="sc-key-title">What it saw</span>' + keyHtml + '</div>' : '') +
          (ev.length ? '<details class="sc-evidence"><summary>All inputs <span class="sc-chip">' + ev.length + '</span></summary><div class="sc-evidence-grid">' + evRows + '</div></details>' : '') +
          '</article>';
      }).join("");
      return '<div class="section-head"><h2>Strategy checks</h2><span class="hint">deterministic evaluator — no LLM</span></div><div class="strategy-check-list">' + blocks + '</div>';
    }
    function llmDecisionDetail(d) {
      var ll = d.llm || {}, s = ll.sizing || {}, v = ll.validation || {};
      var sub = ll.submission, f = ll.facts || {};
      var src = String(ll.source_action || d.source_action || d.action || "").toUpperCase();
      var isMarket = src === "MARKET";
      var isOrder = src === "LIMIT" || isMarket;
      var oi = (d.selected && d.selected.order_intent) || {};
      var html = '<div class="row wrap" style="margin-bottom:10px">' + badge(d.symbol, "neutral") +
        badge(src, isOrder ? "gold" : "neutral") + (isOrder ? sideBadge(d.side) : "") +
        sourceBadge(d.source_stage, d) +
        (ll.decision && ll.decision.confidence != null
          ? ' <span class="badge neutral" title="LLM self-reported; record only, not used in sizing">confidence ' +
            esc(fmt(ll.decision.confidence, 2)) + "</span>" : "") + '</div>';
      html += '<div class="small muted" style="margin-bottom:10px">run ' + esc(ll.run_id || "") +
        ' · ' + esc(fmtTs(d.ts)) + ' · ' +
        esc(ll.is_chat_manual ? "chat manual · model unknown" : ((ll.model && ll.model.id) || "")) + '</div>';
      if (isOrder) {
        var orderFields = isMarket
          ? [["Entry (ref)", fmt(oi.entry != null ? oi.entry : ll.reference_price, 2)],
             ["Stop loss", fmt(oi.stop_loss, 2)],
             ["Take profit", fmt(oi.take_profit, 2)],
             ["Order type", "MARKET"],
             ["Reference price", fmt(ll.reference_price, 2)],
             ["Status", String(ll.status || "—")],
             ["Run", String(ll.run_id || "").slice(0, 16)]]
          : [["Limit", fmt(oi.limit_price != null ? oi.limit_price : oi.entry, 2)],
             ["Stop loss", fmt(oi.stop_loss, 2)],
             ["Take profit", fmt(oi.take_profit, 2)],
             ["Valid for", (ll.valid_for_hours == null ? "—" : ll.valid_for_hours + "h")],
             ["Reference price", fmt(ll.reference_price, 2)],
             ["Valid until", fmtTs(ll.valid_until_ms)],
             ["Status", String(ll.status || "—")],
             ["Run", String(ll.run_id || "").slice(0, 16)]];
        html += '<div class="section-head"><h2>LLM order</h2><span class="hint">raw proposal · validation is advisory</span></div><div class="grid grid-4">' +
          orderFields.map(function (x) { return '<div class="stat"><span class="label">' + esc(x[0]) + '</span><span class="value" style="font-size:13px">' + esc(x[1]) + '</span></div>'; }).join("") + '</div>';
      } else {
        html += '<div class="notice">HOLD — no LLM order.</div>';
      }
      if (ll.rationale) html += '<div class="section-head"><h2>LLM rationale</h2></div><div>' + esc(ll.rationale) + '</div>';
      if (v.valid === false && (v.errors || []).length) {
        html += '<div class="notice warn" style="margin-top:12px"><b>Python validation 提醒（不阻断）</b><ul><li>' +
          v.errors.map(esc).join("</li><li>") + '</li></ul></div>';
      } else if (v.valid === true) {
        html += '<div class="notice" style="margin-top:12px">Python validation 通过</div>';
      }
      if (sub) {
        var subStatus = sub.status === "pending" ? "LIVE LIMIT 已挂单" : (sub.status === "filled" ? "LIVE 已成交" : sub.status);
        html += '<div class="notice" style="margin-top:12px">Live submission: <b>' + esc(subStatus) + '</b>' +
          (sub.order_id ? ' · order ' + esc(sub.order_id) : '') + (sub.error ? ' · ' + esc(sub.error) : '') + '</div>';
      }
      html += '<div class="section-head"><h2>Outcome audit</h2></div>' +
        (d.audit ? '<div class="notice ' + ((d.audit.exit_reason === "tp" || d.audit.exit_reason === "be") ? "" : "warn") + '">' + outcomeBadge(d.audit.exit_reason) +
          ' <span class="mono">' + rowNum(d.audit.pnl_r) + 'R</span> · ' + esc(d.audit.basis || "") + '</div>'
          : '<div class="empty">No resolved outcome audit for this decision yet.</div>');
      html += '<details class="fold" style="margin-top:12px"><summary>Raw LLM decision / provenance</summary><pre class="raw">' +
        esc(JSON.stringify({run_id: ll.run_id, source_action: src, status: ll.status, validation: v,
          sizing: s, facts: f, prompt_hash: ll.prompt_hash, input_hash: ll.input_hash,
          request_params: ll.request_params, usage: ll.usage}, null, 2)) + '</pre></details>';
      html += '<div class="small muted" style="margin-top:8px"><a href="/tools#llm-strategy-run">Open LLM single-run</a></div>';
      return html;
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
      var src = document.getElementById("d2-source").value;
      var q = "?limit=" + limit + "&offset=" + offset + (sym ? "&symbol=" + encodeURIComponent(sym) : "") + (act ? "&action=" + encodeURIComponent(act) : "") + (src ? "&source=" + encodeURIComponent(src) : "");
      var d = await api("/api/decisions" + q); total = d.total;
      if (offset >= total && total > 0) { offset = Math.max(0, Math.floor((total - 1) / limit) * limit); return load(); }
      var sel = document.getElementById("d2-symbol");
      if (sel.options.length <= 1) (d.symbols || []).forEach(function (s) { var o = document.createElement("option"); o.value = s; o.textContent = s; sel.appendChild(o); });
      var c = d.counts || {};
      var hasFilter = !!(sym || act || (src && src !== "all"));
      document.getElementById("d2-count").textContent = hasFilter ? (d.total + " filtered / " + (c.all != null ? c.all : d.total) + " total · " + (c.enter != null ? c.enter + " ENTER · " + c.hold + " HOLD" : "")) : ((c.enter != null ? c.enter + " ENTER · " + c.hold + " HOLD · " : "") + d.total + " total");
      document.getElementById("d2-body").innerHTML = decisionRows(d.rows || [], true, true);
      renderPager((d.rows || []).length);
      document.querySelectorAll("#d2-body tr[data-dec]").forEach(function (tr) { tr.onclick = function () { var a = tr.getAttribute("data-dec").split("|"); showDecision(a[0], a[1]); }; });
    }
    async function showDecision(sym, key) {
      var box = document.getElementById("d2-detail"); box.innerHTML = '<div class="empty">Loading…</div>';
      try {
        var d = await api("/api/decisions/" + encodeURIComponent(sym) + "/" + encodeURIComponent(key));
        if (d.source_stage === "llm_strategy_run") { box.innerHTML = llmDecisionDetail(d); return; }
        var sel = d.selected; var audit = d.audit;
        var html = '<div class="row wrap" style="margin-bottom:10px">' + badge(sym, "neutral") + actionBadge(d.action) + (sel ? sideBadge(sel.side) : "") + (sel ? badge(sel.release, "gold") : "") + (d.source_stage ? badge(d.source_stage, "neutral") : "") + '</div>';
        if (sel) {
          var oi = sel.order_intent || {};
          html += '<div class="section-head"><h2>Selected order</h2><span class="hint">唯一可执行 proposal</span></div><div class="grid grid-4">' +
            [["Release", sel.release], ["Priority", sel.priority], ["Side", sel.side], ["Entry ref", fmt(oi.entry, 2)], ["Stop loss", fmt(oi.stop_loss, 2)], ["Take profit", fmt(oi.take_profit, 2)], ["Order type", oi.order_type || "market"], ["Decision key", String(sel.decision_key || "").slice(0, 12) + "…"]].map(function (x) { return '<div class="stat"><span class="label">' + esc(x[0]) + '</span><span class="value" style="font-size:13px">' + esc(x[1]) + '</span></div>'; }).join("") + '</div>';
        } else { html += '<div class="notice">No selected order — all candidates HOLD.</div>'; }
        html += '<div class="section-head"><h2>Candidates</h2><span class="hint">priority order</span></div>' + '<div class="table-wrap"><table class="table"><thead><tr><th>#</th><th>Release</th><th class="num">Priority</th><th>Action</th><th>Side</th><th>Entry</th><th>SL</th><th>TP</th><th>Suppressed</th></tr></thead><tbody>' + (d.candidates || []).map(function (c, i) { var dd = c.decision || {}; var oi = dd.order_intent || {}; return '<tr><td>' + (i + 1) + '</td><td class="mono">' + esc(c.release) + '</td><td class="num">' + esc(c.priority == null ? "—" : c.priority) + '</td><td>' + actionBadge(dd.action || "hold") + '</td><td>' + esc(dd.side || "—") + '</td><td class="mono">' + fmt(oi.entry, 2) + '</td><td class="mono">' + fmt(oi.stop_loss, 2) + '</td><td class="mono">' + fmt(oi.take_profit, 2) + '</td><td>' + ((d.suppressed_by_priority || []).indexOf(c.release) >= 0 ? badge("by priority", "warn") : "") + '</td></tr>'; }).join("") + '</tbody></table></div>';
        html += strategyChecks(d.candidates || []);
        html += '<div class="section-head"><h2>Outcome audit</h2></div>' + (audit ? '<div class="notice ' + ((audit.exit_reason === "tp" || audit.exit_reason === "be") ? "" : "warn") + '">' + outcomeBadge(audit.exit_reason) + ' <span class="mono">' + rowNum(audit.pnl_r) + 'R</span> · ' + esc(audit.basis || "") + (audit.counterfactual ? " · counterfactual" : "") + '</div>' : '<div class="empty">No resolved outcome audit for this decision yet.</div>');
        html += '<details class="fold" style="margin-top:12px"><summary>Debug / keys (collapsed — for log correlation)</summary><div class="small muted" style="margin:6px 0">Only for troubleshooting: copy the source key / decision key into Logs search or <code>scripts/log_query.py</code>; no API credentials. Collapsed by default so normal review stays clean.</div><pre class="raw">' + esc(JSON.stringify({symbol: sym, key: key, ts: d.ts, source_stage: d.source_stage, action: d.action, release: d.release, selected: sel, audit: audit ? {exit_reason: audit.exit_reason, pnl_r: audit.pnl_r, basis: audit.basis, counterfactual: audit.counterfactual} : null, source_payload: d.source_payload}, null, 2)) + '</pre></details>';
        box.innerHTML = html;
      } catch (e) { box.innerHTML = '<div class="notice warn">Load failed: ' + esc(e.message) + '</div>'; }
    }
    var onFilt = function () { offset = 0; load(); };
    document.getElementById("d2-symbol").onchange = onFilt; document.getElementById("d2-action").onchange = onFilt; document.getElementById("d2-source").onchange = onFilt; document.getElementById("d2-refresh").onclick = load;
    await load();
  }

  async function initAudits() {
    var last = [];
    function oneShotTimeline(r) {
      var pe = r && r.partial_exit;
      if (!pe) return "";
      var partQtyTxt = pe.qty ? (fmt(pe.qty, 4) + " qty") : (pe.partial_frac != null ? Math.round(Number(pe.partial_frac) * 100) + "%" : "partial");
      var remQtyTxt = pe.remaining_qty ? (fmt(pe.remaining_qty, 4) + " rem") : (pe.partial_frac != null ? Math.round((1 - Number(pe.partial_frac)) * 100) + "% runner" : "runner");
      var runnerPx = pe.runner_exit_price != null ? fmt(pe.runner_exit_price, 2) : fmt(r.exit, 2);
      return '<div class="oneshot-timeline">' +
        '<div class="os-step"><span class="os-lbl">1 · Entry (' + esc((r.order_type || "order").toUpperCase()) + ')</span><span class="os-val mono">' + esc(r.side || "") + ' @ ' + esc(fmt(r.entry, 2)) + '</span><span class="small muted">' + esc(fmtTs(r.ts)) + '</span></div>' +
        '<span class="os-arrow">→</span>' +
        '<div class="os-step"><span class="os-lbl">2 · One-Shot +1.0R (' + esc(partQtyTxt) + ')</span><span class="os-val mono">@ ' + esc(fmt(pe.price, 2)) + ' · BE ' + esc(fmt(pe.new_sl, 2)) + '</span><span class="small muted">' + (pe.ts ? esc(fmtTs(pe.ts)) : 'triggered') + '</span></div>' +
        '<span class="os-arrow">→</span>' +
        '<div class="os-step"><span class="os-lbl">3 · Runner Exit (' + esc(remQtyTxt) + ')</span><span class="os-val mono">' + esc(String(r.exit_reason || "").toUpperCase()) + ' @ ' + esc(runnerPx) + '</span><span class="small muted">Blended ' + esc(fmt(r.exit, 2)) + ' · ' + esc(rowNum(r.pnl_r)) + 'R</span></div>' +
      '</div>';
    }
    function renderAuditDetail(r) {
      var tr = r.transport || {};
      var trLbl = tr.kind ? (tr.kind + (tr.mode ? " / " + tr.mode : "")) : (r.mode || "—");
      var k = [
        ["Outcome", outcomeBadge(r.exit_reason) + (r.partial_done ? ' ' + badge("One-Shot", "teal") : ""), true],
        ["Net R", rowNum(r.pnl_r)],
        ["Gross R / Fee R", rowNum(r.gross_r) + " / " + fmt(r.fee_r, 3)],
        ["Net PnL / Fee ($)", (r.net_usdt == null ? "—" : "$" + fmt(r.net_usdt, 2)) + (r.fee_total == null ? "" : " (fee $" + fmt(r.fee_total, 2) + ")")],
        ["Symbol", r.symbol],
        ["Order Type", (r.order_type || "—").toUpperCase()],
        ["Model / Release", (r.strategy || "—") + " · " + (r.release || "—")],
        ["Transport / Mode", trLbl],
        ["Side", r.side || "—"],
        ["Entry → Exit (VWAP)", fmt(r.entry, 2) + " → " + fmt(r.exit, 2)],
        ["Orig SL / TP", fmt(r.sl, 2) + " / " + fmt(r.tp, 2)],
        ["Bars held / Wait", (r.bars_held == null ? "—" : r.bars_held) + " / " + (r.fill_wait_bars == null ? "—" : r.fill_wait_bars + " bars")],
        ["Decision TS", fmtTs(r.ts)],
        ["Exit TS", fmtTs(r.exit_ts)],
        ["Qty", r.qty == null ? "—" : fmt(r.qty, 4)],
        ["Hard Guard", r.hard_guard_allowed == null ? "—" : (r.hard_guard_allowed ? "PASS" : "BLOCKED")]
      ];
      return oneShotTimeline(r) +
        '<div class="grid grid-4">' + k.map(function (x) { return '<div class="stat"><span class="label">' + esc(x[0]) + '</span><span class="value" style="font-size:13px">' + (x[2] === true ? x[1] : esc(x[1])) + '</span></div>'; }).join("") + '</div>' +
        '<div class="notice" style="margin-top:14px">' + (r.actual ? 'Actual execution audit · basis <code>executed_order</code> · mode ' + esc(r.mode || '—') + ' · execution_ref ' + esc(r.execution_ref || '—') + '.' : 'Counterfactual audit · basis <code>' + esc(r.basis || 'llm_counterfactual') + '</code> · simulated on closed 15m bars with active One-Shot ExitPolicy.') + '</div>' +
        '<details class="fold" style="margin-top:10px"><summary>Debug / keys</summary><pre class="raw">' + esc(JSON.stringify({key: r.key, source_key: r.source_key, source_stage: r.source_stage, partial_exit: r.partial_exit, transport: r.transport, deadline_ms: r.deadline_ms}, null, 2)) + '</pre></details>';
    }
    async function load() {
      var sym = document.getElementById("a2-symbol").value; var out = document.getElementById("a2-outcome").value;
      var raw = document.getElementById("a2-basis").value;
      var bas = raw.indexOf("actual") === 0 ? "actual" : raw;
      var mode = raw === "actual_live" ? "live" : raw === "actual_paper" ? "paper" : "";
      var q = "?basis=" + encodeURIComponent(bas) + (mode ? "&mode=" + mode : "") + (sym ? "&symbol=" + encodeURIComponent(sym) : "") + (out ? "&outcome=" + encodeURIComponent(out) : "");
      var d = await api("/api/audits" + q); last = d.rows || [];
      var sel = document.getElementById("a2-symbol"); if (sel.options.length <= 1) (d.symbols || []).forEach(function (s) { var o = document.createElement("option"); o.value = s; o.textContent = s; sel.appendChild(o); });
      document.getElementById("a2-body").innerHTML = auditRows(last);
      document.querySelectorAll("#a2-body tr[data-audit]").forEach(function (tr) { tr.onclick = function () { var r = last.filter(function (x) { return x.key === tr.getAttribute("data-audit"); })[0]; if (r) document.getElementById("a2-detail").innerHTML = renderAuditDetail(r); }; });
    }
    document.getElementById("a2-symbol").onchange = load; document.getElementById("a2-outcome").onchange = load; document.getElementById("a2-basis").onchange = load; document.getElementById("a2-refresh").onclick = load;
    document.getElementById("a2-run").onclick = async function () {
      var sym = document.getElementById("a2-symbol").value;
      var note = document.getElementById("a2-note"); note.textContent = "running LLM audit" + (sym ? " (" + sym + ")" : " (all symbols)") + "…";
      try {
        var url = "/api/audits/run" + (sym ? "?symbol=" + encodeURIComponent(sym) : "");
        var r = await api(url, {method: "POST"});
        note.textContent = "LLM audit " + (sym || "ALL") + ": decisions=" + (r.decisions || 0) + " resolved=" + (r.resolved || 0) + " written=" + (r.written || 0) + " open=" + (r.open || 0) + " pending=" + (r.pending || 0);
        await load();
      } catch (e) { note.textContent = "audit failed: " + e.message; }
    };
    await load();
  }

  async function initPerformance() {
    var curBasisRaw = "actual_live";
    var curDays = "";
    function drawEquity(eq, metric, basis, usdtAvailable) {
      var svg = document.getElementById("p2-equity"); var W = 900, H = 260, L = 52, R = 16, T = 16, B = 30;
      var tip = document.getElementById("p2-equity-tip"), detail = document.getElementById("p2-equity-detail");
      if (tip) tip.hidden = true; if (detail) { detail.hidden = true; detail.innerHTML = ""; }
      if (metric === "usdt" && !usdtAvailable) {
        var umsg = basis === "actual" ? "No actual closed trades in this window yet — switch to Live + Paper or All." : "Net PnL (USDT) is only available for actual executed trades (qty × net). Switch Metric to Net R for counterfactual audits.";
        svg.innerHTML = '<text x="20" y="40" fill="#7f90a8" font-size="12">' + esc(umsg) + '</text>';
        return;
      }
      if (!eq || eq.length < 1) {
        var msg = basis === "actual" ? "No actual closed trades in this view yet — try switching to Live + Paper or LLM Audit." : "No resolved audits yet — click Run LLM Audit on the Audits page.";
        svg.innerHTML = '<text x="20" y="40" fill="#7f90a8" font-size="12">' + esc(msg) + '</text>';
        return;
      }
      var hasTs = eq.some(function (p) { return Number(p.exit_ts || 0) > 0; });
      var map = {}, order = [];
      eq.forEach(function (p, idx) {
        var key = hasTs ? String(p.exit_ts) : String(idx);
        if (!map[key]) { map[key] = {key: key, t: hasTs ? Number(p.exit_ts) : 0, trades: [], pnl_r: 0, group_usdt: 0, dd_r: 0}; order.push(map[key]); }
        var g = map[key]; g.trades.push(p); g.pnl_r += Number(p.pnl_r || 0); g.group_usdt += Number(p.net_usdt || 0); g.dd_r = Math.min(g.dd_r, Number(p.dd_r || 0));
      });
      var rr = 0, uu = 0;
      order.forEach(function (g) { rr += g.pnl_r; uu += g.group_usdt; g.r = rr; g.usdt = uu; });
      var vals = order.map(function (g) { return metric === "usdt" ? g.usdt : g.r; });
      var series = [0].concat(vals);
      var t0 = hasTs ? Math.min.apply(null, order.map(function (g) { return g.t; })) - 1 : 0;
      var t1 = hasTs ? Math.max.apply(null, order.map(function (g) { return g.t; })) : order.length;
      function Xidx(i) {
        if (i === 0) return L;
        if (!hasTs) return L + i * (W - L - R) / Math.max(1, order.length);
        return L + (order[i - 1].t - t0) / Math.max(1, t1 - t0) * (W - L - R);
      }
      var mn = Math.min.apply(null, [0].concat(series)); var mx = Math.max.apply(null, [0].concat(series)); var span = (mx - mn) || 1;
      function Y(v) { return T + (mx - v) / span * (H - T - B); }
      var pts = series.map(function (v, i) { return Xidx(i).toFixed(1) + "," + Y(v).toFixed(1); }).join(" ");
      function fmtVal(v) {
        if (metric === "usdt") return (v >= 0 ? "+$" : "-$") + Math.abs(v).toFixed(2);
        return (v >= 0 ? "+" : "") + v.toFixed(2) + "R";
      }
      function tradeLine(t) {
        return [t.symbol, (t.side || "").toUpperCase(), (t.order_type || "").toUpperCase(), (t.exit_reason || "").toUpperCase() + (t.partial_done ? " [1S]" : ""), rowNum(t.pnl_r) + "R",
          (t.actual ? "ACTUAL " + (t.mode || "") : (t.basis || "audit")),
          t.net_usdt == null ? "" : "$" + Number(t.net_usdt).toFixed(2)].filter(function (x) { return x !== ""; }).join(" · ");
      }
      function groupHtml(g, full) {
        var cumVal = metric === "usdt" ? "$" + fmt(g.usdt, 2) : rowNum(g.r) + "R";
        var head = fmtTs(g.t) + " · " + g.trades.length + " trade" + (g.trades.length > 1 ? "s" : "");
        var sub = "net " + rowNum(g.pnl_r) + "R" + (metric === "usdt" ? " ($" + fmt(g.group_usdt, 2) + ")" : "") + " · cum " + cumVal + (g.dd_r < 0 ? " · DD " + g.dd_r.toFixed(2) + "R" : "");
        var rows = g.trades.map(function (t) { return '<div class="ct-trade">' + esc(tradeLine(t)) + '</div>'; }).join("");
        if (full) return '<div class="ct-head">' + esc(head) + '</div><div class="ct-sub">' + esc(sub) + '</div><div class="ct-trades">' + rows + '</div><div class="small muted" style="margin-top:6px">Pinned · <a href="/audits">Open Audits →</a></div>';
        return '<div class="ct-head">' + esc(head) + '</div><div class="ct-sub">' + esc(sub) + '</div><div class="ct-trades">' + rows + '</div>';
      }
      var ticks = [mx, (mx + mn) / 2, mn]; var grid = ticks.map(function (v) { return '<line x1="' + L + '" y1="' + Y(v).toFixed(1) + '" x2="' + (W - R) + '" y2="' + Y(v).toFixed(1) + '" stroke="#233043" stroke-dasharray="3 4"/><text x="' + (L - 8) + '" y="' + (Y(v) + 4).toFixed(1) + '" text-anchor="end" fill="#7f90a8" font-size="10">' + esc(fmtVal(v)) + '</text>'; }).join("");
      var dots = order.map(function (g, i) {
        var x = Xidx(i + 1).toFixed(1), y = Y(vals[i]).toFixed(1);
        var allTp = g.trades.every(function (t) { return t.exit_reason === "tp"; });
        var allBe = g.trades.every(function (t) { return t.exit_reason === "be"; });
        var allSl = g.trades.every(function (t) { return t.exit_reason === "sl"; });
        var color = allTp ? "#6fbf8f" : allBe ? "#4ecdc4" : allSl ? "#e07a7a" : (g.pnl_r > 0 ? "#4ecdc4" : g.pnl_r < 0 ? "#e07a7a" : "#d4a348");
        var aria = fmtTs(g.t) + " · " + g.trades.length + " trade(s) · net " + rowNum(g.pnl_r) + "R · cum " + (metric === "usdt" ? "$" + fmt(g.usdt, 2) : rowNum(g.r) + "R");
        return '<circle cx="' + x + '" cy="' + y + '" r="' + (3.2 + Math.min(2, g.trades.length - 1) * 0.7).toFixed(1) + '" fill="' + color + '" stroke="#0b0f16" stroke-width="1" pointer-events="none"/>' +
          '<circle cx="' + x + '" cy="' + y + '" r="11" fill="transparent" data-g="' + i + '" tabindex="0" role="button" aria-label="' + esc(aria) + '" style="cursor:pointer"/>';
      }).join("");
      var firstLabel = hasTs ? new Date(Math.min.apply(null, order.map(function (g) { return g.t; }))).toLocaleDateString(undefined, {month: "short", day: "numeric"}) : "start";
      var lastLabel = hasTs ? new Date(Math.max.apply(null, order.map(function (g) { return g.t; }))).toLocaleDateString(undefined, {month: "short", day: "numeric"}) : "latest";
      var lastVal = series[series.length - 1];
      svg.setAttribute("preserveAspectRatio", "xMidYMid meet");
      svg.innerHTML = grid + '<line x1="' + L + '" y1="' + Y(0).toFixed(1) + '" x2="' + (W - R) + '" y2="' + Y(0).toFixed(1) + '" stroke="#324258"/>' +
        '<polyline fill="none" stroke="#d4a348" stroke-width="2" stroke-linejoin="round" points="' + pts + '"/>' + dots +
        '<text x="' + L + '" y="' + (H - 8) + '" fill="#7f90a8" font-size="10">' + esc(firstLabel) + '</text><text x="' + (W - R) + '" y="' + (H - 8) + '" text-anchor="end" fill="#7f90a8" font-size="10">' + esc(lastLabel) + '</text>' +
        '<text x="' + (W - R) + '" y="' + (Y(lastVal) - 8).toFixed(1) + '" text-anchor="end" fill="' + (lastVal >= 0 ? "#6fbf8f" : "#e07a7a") + '" font-size="11">' + esc(fmtVal(lastVal)) + '</text>';
      var hits = svg.querySelectorAll("[data-g]");
      function pin(el) { var i = Number(el.getAttribute("data-g")); if (detail) { detail.innerHTML = groupHtml(order[i], true); detail.hidden = false; } }
      function showTip(el) {
        if (!tip) return;
        var i = Number(el.getAttribute("data-g"));
        tip.innerHTML = groupHtml(order[i], false); tip.hidden = false;
        var r = el.getBoundingClientRect(); var tw = tip.offsetWidth, th = tip.offsetHeight;
        var left = Math.min(Math.max(8, r.left + r.width / 2 - tw / 2), Math.max(8, window.innerWidth - tw - 8));
        var top = r.top - th - 12; if (top < 8) top = r.bottom + 12;
        tip.style.left = left + "px"; tip.style.top = top + "px";
      }
      function hideTip() { if (tip) tip.hidden = true; }
      hits.forEach(function (el) {
        el.addEventListener("mouseenter", function () { showTip(el); });
        el.addEventListener("focus", function () { showTip(el); });
        el.addEventListener("mouseleave", hideTip);
        el.addEventListener("blur", hideTip);
        el.addEventListener("click", function () { pin(el); });
        el.addEventListener("keydown", function (ev) { if (ev.key === "Enter") pin(el); });
      });
    }
    function outcomeBarHtml(d) {
      var tot = Number(d.n || 0);
      if (!tot) return "";
      var segs = [
        ["seg-tp", Number(d.tp_n || 0), "TP"],
        ["seg-be", Number(d.be_n || 0), "BE"],
        ["seg-man", Number(d.manual_n || 0), "MANUAL"],
        ["seg-to", Number(d.timeout_n || 0), "TIMEOUT"],
        ["seg-sl", Number(d.sl_n || 0), "SL"]
      ].filter(function (s) { return s[1] > 0; });
      return '<div class="kpi-subbar" title="' + esc(segs.map(function (s) { return s[2] + " " + s[1]; }).join(" · ")) + '">' +
        segs.map(function (s) { return '<span class="' + s[0] + '" style="width:' + (s[1] / tot * 100).toFixed(1) + '%"></span>'; }).join("") + '</div>';
    }
    function renderBySymbol(bySym) {
      var keys = Object.keys(bySym || {});
      if (!keys.length) return '<tr><td colspan="5" class="muted">No resolved trades</td></tr>';
      keys.sort(function (a, b) { return Number((bySym[b] || {}).net_r || 0) - Number((bySym[a] || {}).net_r || 0); });
      var maxAbs = Math.max.apply(null, [0.5].concat(keys.map(function (k) { return Math.abs(Number((bySym[k] || {}).net_r || 0)); })));
      return keys.map(function (k) {
        var r = bySym[k] || {};
        var nr = Number(r.net_r || 0);
        var w = Math.min(50, Math.abs(nr) / maxAbs * 50).toFixed(1);
        var fill = '<span class="sym-r-fill ' + (nr >= 0 ? 'pos' : 'neg') + '" style="width:' + w + '%"></span>';
        return '<tr><td class="mono" data-label="Symbol">' + esc(k) + '</td>' +
          '<td class="num" data-label="n">' + esc(r.n) + '</td>' +
          '<td data-label="Net R"><div class="sym-r-cell"><div class="sym-r-track"><span class="sym-r-mid"></span>' + fill + '</div><span class="mono" style="min-width:56px;text-align:right">' + esc(rowNum(nr)) + '</span></div></td>' +
          '<td class="num mono" data-label="Net $">' + (r.net_usdt == null ? "—" : "$" + esc(fmt(r.net_usdt, 2))) + '</td>' +
          '<td class="num" data-label="Win">' + (r.win_rate == null ? "—" : (r.win_rate * 100).toFixed(1) + "%") + '</td></tr>';
      }).join("");
    }
    async function load() {
      var sym = document.getElementById("p2-symbol").value;
      var bas = curBasisRaw.indexOf("actual") === 0 ? "actual" : curBasisRaw;
      var mode = curBasisRaw === "actual_live" ? "live" : curBasisRaw === "actual_paper" ? "paper" : "";
      var metric = (document.getElementById("p2-metric") || {}).value || "r";
      var q = "?basis=" + encodeURIComponent(bas) + (mode ? "&mode=" + mode : "") + (sym ? "&symbol=" + encodeURIComponent(sym) : "") + (curDays ? "&days=" + encodeURIComponent(curDays) : "");
      var d = await api("/api/performance" + q);
      var bb = document.getElementById("p2-basis-badge");
      if (bb) { bb.textContent = "source: " + (d.basis_label || bas); bb.className = "badge " + (bas === "actual" ? "bull" : bas === "llm" ? "gold" : "warn"); }
      var sel = document.getElementById("p2-symbol");
      if (sel.options.length <= 1) (d.symbols || []).forEach(function (s) { var o = document.createElement("option"); o.value = s; o.textContent = s; sel.appendChild(o); });
      var osRate = d.one_shot_rate == null ? "—" : (d.one_shot_rate * 100).toFixed(1) + "% (" + (d.partial_n || 0) + "/" + (d.n || 0) + ")";
      var k = [
        ["Net PnL (USDT)", d.net_usdt == null ? "—" : (d.net_usdt >= 0 ? "+$" : "-$") + fmt(Math.abs(d.net_usdt), 2), (d.n || 0) + " closed"],
        ["Net R", rowNum(d.net_r), "gross " + rowNum(d.gross_r)],
        ["Win Rate", d.win_rate == null ? "—" : (d.win_rate * 100).toFixed(1) + "%", "TP " + (d.tp_n || 0) + " · BE " + (d.be_n || 0) + " · SL " + (d.sl_n || 0) + (d.manual_n ? " · M " + d.manual_n : ""), outcomeBarHtml(d)],
        ["Profit Factor", fmt(d.pf, 2), "worst " + rowNum(d.worst_r) + "R"],
        ["Max DD (R)", fmt(d.max_dd_r, 2), "peak-to-trough"],
        ["Avg R / Trade", rowNum(d.avg_r), "expectancy"],
        ["One-Shot Trigger", osRate, "+1.0R partial TP"],
        ["Fee Drag (R)", fmt(d.fee_r, 3), "round-trip cost"]
      ];
      document.getElementById("p2-kpis").innerHTML = k.map(function (x) {
        return '<section class="card"><div class="stat"><span class="label">' + esc(x[0]) + '</span><span class="value mono" style="font-size:16px">' + esc(x[1]) + '</span>' + (x[2] ? '<span class="meta">' + esc(x[2]) + '</span>' : '') + (x[3] || '') + '</div></section>';
      }).join("");
      drawEquity(d.equity || [], metric, bas, d.net_usdt != null);
      document.getElementById("p2-by-symbol").innerHTML = renderBySymbol(d.by_symbol || {});
      var g = Object.keys(d.by_outcome || {}).map(function (k) { return Object.assign({name: "Outcome · " + k.toUpperCase()}, d.by_outcome[k]); })
        .concat(Object.keys(d.by_side || {}).map(function (k) { return Object.assign({name: "Side · " + k.toUpperCase()}, d.by_side[k]); }))
        .concat(Object.keys(d.by_order_type || {}).filter(function (k) { return k !== "unknown"; }).map(function (k) { return Object.assign({name: "Order · " + k.toUpperCase()}, d.by_order_type[k]); }));
      document.getElementById("p2-groups").innerHTML = tableRows(g);
      document.getElementById("p2-trades").innerHTML = (d.trades || []).map(function (r) {
        var osTag = r.partial_done ? ' <span class="badge teal">1S</span>' : '';
        return '<tr><td class="mono" data-label="Time">' + esc(fmtTs(r.exit_ts || r.ts)) + '</td><td class="mono" data-label="Symbol">' + esc(r.symbol) + '</td><td data-label="Order">' + (r.order_type ? badge(String(r.order_type).toUpperCase(), "neutral") : '<span class="muted">—</span>') + '</td><td data-label="Side">' + sideBadge(r.side) + '</td><td data-label="Outcome">' + outcomeBadge(r.exit_reason) + osTag + '</td><td class="num mono" data-label="Net R">' + rowNum(r.pnl_r) + '</td><td class="num mono" data-label="Net $">' + (r.net_usdt == null ? "—" : "$" + esc(fmt(r.net_usdt, 2))) + '</td><td data-label="Basis">' + actualBadge(r) + '</td></tr>';
      }).join("") || '<tr><td colspan="8" class="muted">No resolved audits</td></tr>';
    }
    document.querySelectorAll("#p2-source-pills [data-p2-basis]").forEach(function (btn) {
      btn.onclick = function () {
        curBasisRaw = btn.getAttribute("data-p2-basis");
        document.querySelectorAll("#p2-source-pills .seg-pill").forEach(function (b) { b.classList.toggle("active", b === btn); });
        load();
      };
    });
    document.querySelectorAll("#p2-window-pills [data-p2-days]").forEach(function (btn) {
      btn.onclick = function () {
        curDays = btn.getAttribute("data-p2-days");
        document.querySelectorAll("#p2-window-pills .seg-pill").forEach(function (b) { b.classList.toggle("active", b === btn); });
        load();
      };
    });
    document.getElementById("p2-symbol").onchange = load; document.getElementById("p2-metric").onchange = load; document.getElementById("p2-refresh").onclick = load;
    await load();
  }

  async function initData() {
    var d = await api("/api/data");
    var p = d.profile || {};
    var rt = d.runtime || {};
    var llm = rt.llm || {};
    var lg = rt.light_gate || {};
    var ep = rt.exit_policy || {};
    var os = ep.one_shot || {};
    var hg = rt.hard_guard || {};

    function cfgCard(title, pill, kvs) {
      return '<section class="card"><div class="cfg-card-title"><h3>' + esc(title) + '</h3>' + pill + '</div>' +
        kvs.map(function (kv) { return '<div class="cfg-kv"><span class="k">' + esc(kv[0]) + '</span><span class="v mono">' + esc(kv[1]) + '</span></div>'; }).join("") + '</section>';
    }

    var triggersOn = [
      lg.enable_near_prior_day_va ? "PDVA" : null,
      lg.enable_fresh_macro_breakout ? "Breakout" : null,
      lg.enable_fresh_macro_volume_surge ? "VolSurge" : null,
      lg.enable_vol_expansion ? "VolExp" : null,
      lg.enable_positioning_extreme ? "PosExt" : null
    ].filter(Boolean).join(" · ");

    var cards = [
      cfgCard("Timeframe Profile", badge(p.id || "—", "bull"), [
        ["Micro / Macro", (p.micro || "—") + " / " + (p.macro || "—")],
        ["Decision Boundary", "Closed " + (p.macro || "1h") + " bar"],
        ["Order / Exit Heartbeat", "15s fast poll"],
        ["Cross Assets", (rt.cross_assets || []).join(", ") || "—"]
      ]),
      cfgCard("LLM Strategy Engine", badge(llm.provider || "llm", "gold"), [
        ["Model", llm.model || "—"],
        ["Prompt", llm.prompt_id || "—"],
        ["Temp / Thinking", (llm.temperature != null ? llm.temperature : "—") + " · " + (llm.thinking || "—") + " (" + (llm.reasoning_effort || "—") + ")"],
        ["Max Tokens / Timeout", (llm.max_output_tokens || "—") + " / " + (llm.timeout_seconds || "—") + "s"]
      ]),
      cfgCard("Light Gate (0-Cost Filter)", badge("ATR ≥ " + (lg.min_micro_atr_pct != null ? lg.min_micro_atr_pct : "—") + "%", "neutral"), [
        ["Active Triggers", triggersOn || "—"],
        ["Order Cooldown", (lg.cooldown_macro_bars || 4) + "× macro (" + (lg.order_cooldown_hours || 4) + "h)"],
        ["HOLD Cooldown", (lg.hold_cooldown_macro_bars || 2) + "× macro (" + (lg.hold_cooldown_hours || 2) + "h)"],
        ["Fresh Event Bypass", lg.hold_fresh_event_bypass ? "ON (Breakout / VolSurge)" : "OFF"]
      ]),
      cfgCard("One-Shot ExitPolicy v2", badge(os.enabled ? "ACTIVE" : "FIXED", os.enabled ? "teal" : "neutral"), [
        ["Partial Trigger", "+" + (os.trigger_r != null ? os.trigger_r : 1.0) + "R (15s intrabar)"],
        ["Partial Take Profit", os.partial_frac != null ? Math.round(os.partial_frac * 100) + "%" : "—"],
        ["Runner Breakeven SL", "entry +" + (os.be_offset_r != null ? os.be_offset_r : 0.15) + "R"],
        ["Runner TP Floor", "max(orig TP, " + (os.min_runner_tp_r != null ? os.min_runner_tp_r : 2.0) + "R)"]
      ]),
      cfgCard("Hard Guard & Cost Model", badge("fee_r ≤ " + (hg.max_fee_r || 0.25), "warn"), [
        ["Max Fee / Risk", String(hg.max_fee_r != null ? hg.max_fee_r : 0.25) + "R"],
        ["Min Gross R:R", String(hg.min_rr_gross != null ? hg.min_rr_gross : 1.0) + " : 1"],
        ["Round-Trip Fee", (ep.round_trip_fee_pct != null ? ep.round_trip_fee_pct + "%" : "—")],
        ["Min Partial Notional", "$" + (os.min_notional_usdt != null ? os.min_notional_usdt : 10)]
      ])
    ];
    document.getElementById("data2-profile").innerHTML = cards.join("");

    var inst = d.instruments || {};
    var bindings = d.bindings || {};
    document.getElementById("data2-instruments").innerHTML = Object.keys(inst).map(function (s) {
      var x = inst[s] || {};
      var b = ((bindings[s] || {}).strategies || [])[0] || {};
      var exSym = x.execution_symbol || s;
      var exCell = exSym !== s ? badge(exSym, "teal") : '<span class="mono muted">' + esc(exSym) + '</span>';
      var feeTxt = (x.maker_fee_pct != null && x.taker_fee_pct != null)
        ? (x.maker_fee_pct + "% / " + x.taker_fee_pct + "%")
        : (x.round_trip_fee_pct != null ? x.round_trip_fee_pct + "%" : "—");
      return '<tr><td class="mono" data-label="Symbol"><b>' + esc(s) + '</b></td>' +
        '<td data-label="Exec Pair">' + exCell + '</td>' +
        '<td class="mono small" data-label="Active Engine">' + badge("LLM", "gold") + ' ' + esc(b.model || llm.model || "—") + ' · ' + esc(b.release || "—") + '</td>' +
        '<td class="num mono" data-label="Qty Prec">' + esc(x.precision_qty != null ? x.precision_qty : "—") + '</td>' +
        '<td class="num mono" data-label="Price Prec">' + esc(x.precision_price != null ? x.precision_price : "—") + '</td>' +
        '<td class="num mono" data-label="Min Qty">' + esc(x.min_order_qty != null ? x.min_order_qty : "—") + '</td>' +
        '<td class="num mono" data-label="SL Slip Buffer">' + esc(x.sl_slippage_buffer != null ? x.sl_slippage_buffer : "—") + '</td>' +
        '<td class="num mono" data-label="Maker / Taker">' + esc(feeTxt) + '</td></tr>';
    }).join("") || '<tr><td colspan="8" class="muted">No instruments configured.</td></tr>';

    var rows = Object.keys(d.symbols || {}).map(function (s) {
      var x = d.symbols[s] || {}; var c = x.decisions || {}; var led = x.ledger || {}; var fc = x.forecast || {};
      var fcBadge = fc.targets_ready >= fc.targets_total && fc.targets_total > 0
        ? badge(fc.targets_ready + "/" + fc.targets_total, "bull")
        : badge((fc.targets_ready || 0) + "/" + (fc.targets_total || 4), "warn");
      var rawTxt = (x.raw_last_micro ? fmtTs(x.raw_last_micro) : "—");
      var paperClosed = led.paper_closed || 0;
      return '<tr><td class="mono" data-label="Symbol"><b>' + esc(s) + '</b></td>' +
        '<td class="mono small" data-label="Raw Latest">' + esc(rawTxt) + '</td>' +
        '<td class="num" data-label="Observations">' + esc(x.observations) + (x.last ? ' <span class="small muted">(' + esc(fmtFileTs(x.last)) + ')</span>' : '') + '</td>' +
        '<td class="mono small" data-label="TimesFM Forecast">' + fcBadge + (fc.last ? ' <span class="muted">' + esc(fmtFileTs(fc.last)) + '</span>' : '') + '</td>' +
        '<td class="num" data-label="LLM Runs">' + esc(c.llm_strategy_run || 0) + '</td>' +
        '<td class="num" data-label="LLM Audits">' + esc(c.llm_outcome_audit || 0) + '</td>' +
        '<td class="num" data-label="Actual Audits">' + esc(c.execution_outcome_audit || 0) + '</td>' +
        '<td class="num" data-label="Ledger Closed">' + esc(led.closed || 0) + (paperClosed ? ' <span class="small muted">(paper ' + esc(paperClosed) + ')</span>' : '') + '</td></tr>';
    }).join("");
    document.getElementById("data2-symbols").innerHTML = rows || '<tr><td colspan="8" class="muted">No symbols.</td></tr>';
  }

  async function initLive() {
    var liveAvailable = false, state = {}, symbolList = [], accountData = {}, previewCache = {}, livePollInFlight = false;
    var MODE_KEY = "binarystar.live.mode";
    var liveMode = "paper";
    try { if (localStorage.getItem(MODE_KEY) === "live") liveMode = "live"; } catch (e) {}
    function modeFor(sym) {
      var x = (window.__liveSessions || {})[sym] || {};
      if (x.running || x.stopping) return x.mode === "paper" ? "paper" : "live";
      return liveMode;
    }
    function isPaperMode(sym) { return modeFor(sym) === "paper"; }
    function execModeLabel(m) { return m === "paper" ? "Paper Live" : "Live"; }
    function modePill(m) { return '<span class="mode-pill ' + (m === "paper" ? 'paper' : 'live') + '">' + (m === "paper" ? 'PAPER LIVE' : 'LIVE') + '</span>'; }
    function val(id) { var x = (document.getElementById(id).value || "").trim(); return x === "" ? null : Number(x); }
    function currentSymbol() { return document.querySelector("#live-sections [data-live-section]") ? document.querySelector("#live-sections [data-live-section]").getAttribute("data-live-section") : null; }
    function getState(sym) { if (!state[sym]) state[sym] = {risk: "1", cap: "", equity: "1000", strategy: "llm"}; return state[sym]; }
    function riskErrorFor(sym) {
      var raw = (getState(sym).risk || "").trim();
      if (raw === "") return "";
      var r = Number(raw);
      if (!isFinite(r) || r <= 0 || r > 100 || Math.abs(r * 10 - Math.round(r * 10)) > 1e-9) return "Use one decimal place, >0 and <=100 (e.g. 0.1, 0.5, 1.0).";
      return "";
    }
    function capErrorFor(sym) {
      var raw = (getState(sym).cap || "").trim();
      if (raw === "") return ""; // blank = no cap
      var v = Number(raw);
      if (!isFinite(v) || v <= 0) return "Cap must be > 0 (blank = no cap).";
      return "";
    }
    function riskDisabled(sym, session) { return !!(session && (session.running || session.stopping)); }
    function badgeText(t, cls) { return badge(t, cls); }
    function lifecycleHtml(lc, session) {
      var active = !!(session && session.running);
      if (!lc) return '<div class="live-preview-empty">' + (active ? 'No decision / execution yet — waiting for next 15m close.' : 'No session running — Start ' + (liveMode === 'paper' ? 'Paper' : 'Live') + ' to begin.') + '</div>';
      var nodes = lc.nodes || {};
      // Old paper/actual ledger rows must not render as the current live session's rail.
      if (session && session.started_ts && lc.state === "closed" && nodes.closed && nodes.closed.ts && nodes.closed.ts < session.started_ts) {
        return '<div class="live-preview-empty">' + (active ? 'No trade in this session yet — waiting for next 15m close.' : 'No session running — Start ' + (liveMode === 'paper' ? 'Paper' : 'Live') + ' to begin.') + '</div>';
      }
      if (lc.state === "hold") {
        var hd = (session && session.last_decision) || {};
        if (hd.checks && hd.checks.length) return "";
        return '<div class="live-preview-empty">No new entry — HOLD' + ((hd.reason_codes || []).length ? ' · ' + esc((hd.reason_codes || []).map(humanizeCode).join(" · ")) : '') + '</div>';
      }
      var order = [["selected", "Selected"], ["pending", "Pending"], ["entered", "Entered"], ["protected", "Protected"], ["closed", "Closed"]];
      return '<div class="lifecycle">' + order.map(function (x) {
        var n = nodes[x[0]] || {}; var st = n.state || "pending";
        return '<div class="lc-step ' + esc(st) + '"><span class="lc-dot"></span><div class="lc-label">' + esc(x[1]) + '</div>' +
          (n.detail ? '<div class="lc-detail" title="' + esc(n.detail) + '">' + esc(n.detail) + '</div>' : '') +
          (n.ts ? '<div class="lc-ts">' + esc(fmtTs(n.ts)) + '</div>' : '') + '</div>';
      }).join("") + '</div>';
    }
    function decisionStrip(session) {
      var d = session && session.last_decision;
      if (!d) return '<div class="live-decision-strip">latest decision: <span class="muted">—</span></div>';
      var rc = (d.reason_codes || []).map(function (x) { return humanizeCode(x); }).join(" · ");
      var stillOpen = (d.action === "hold" && (session.position || session.pending)) ? ' <span class="badge warn">position still open</span>' : '';
      return '<div class="live-decision-strip">latest signal: ' + actionBadge(d.action) +
        (d.release ? ' <span class="mono">' + esc(d.release) + '</span>' : '') +
        (rc ? ' · <span class="mono">' + esc(rc) + '</span>' : '') +
        (d.ts ? ' · <span class="mono">' + esc(fmtTs(d.ts)) + '</span>' : '') + stillOpen + '</div>';
    }
    function previewText(d) {
      if (!d) return "";
      if (d.ok === false) {
        if (d.reason === "no_selected_decision") return '<div class="live-preview-empty">Size preview: latest decision is HOLD — no ENTER to size. A preview appears when a new ENTER is selected.</div>';
        if (d.reason === "equity_unavailable") return '<div class="live-preview-empty">Size preview: equity unavailable — no new entry should be opened. ' + esc(d.error || "") + '</div>';
        return '<div class="live-preview-empty">Size preview: SKIP — ' + esc(d.reason || "not executable") +
          ' · risk base $' + esc(fmt(d.risk_base_usdt, 2)) + ' · risk ' + esc(d.risk_pct_effective) + '% = $' + esc(fmt(d.risk_usdt, 2)) +
          ' · qty ' + esc(fmt(d.qty, 6)) + ' &lt; min qty ' + esc(d.min_order_qty) +
          (d.equity_source === "preview_default_1000" ? ' · <b>LIVE DISABLED: preview $1000 is NOT account equity</b>' : '') + '</div>';
      }
      var eqLabel = d.equity_source === "snapshot" ? "equity snapshot (Start / each cycle)" : d.equity_source === "binance" ? "Binance realtime" : d.equity_source === "preview_default_1000" ? "preview $1000 (NOT account equity)" : d.equity_source === "cap" ? "cap" : String(d.equity_source || "—");
      return '<div class="live-preview-empty">Size preview: risk base <b>$' + esc(fmt(d.risk_base_usdt, 2)) + '</b> (' + esc(eqLabel) + ') · risk ' + esc(d.risk_pct_effective) + '% = <b>$' + esc(fmt(d.risk_usdt, 2)) + '</b> · qty ' + esc(fmt(d.qty, 6)) + ' · notional $' + esc(fmt(d.notional_usdt, 2)) + ' · entry/SL/TP ' + esc(fmt(d.entry_ref, 2)) + ' / ' + esc(fmt(d.stop_loss, 2)) + ' / ' + esc(fmt(d.take_profit, 2)) +
        (d.current_action && d.current_action !== "enter" ? ' · <span class="badge warn">latest=HOLD; preview uses latest ENTER</span>' : '') +
        (d.equity_source === "preview_default_1000" ? ' · <b>LIVE DISABLED: preview $1000 is NOT account equity</b>' : '') + '</div>';
    }
    function laneGeometry(entry, sl, tp, mark) {
      var hasRange = sl > 0 && tp > 0 && Math.abs(tp - sl) > 1e-9;
      var lo, hi;
      if (hasRange) {
        var pts = [sl, tp];
        if (isFinite(entry) && entry > 0) pts.push(entry);
        if (isFinite(mark) && mark > 0) pts.push(mark);
        lo = Math.min.apply(null, pts);
        hi = Math.max.apply(null, pts);
      }
      else { lo = Math.min(entry, mark || entry); hi = Math.max(entry, mark || entry); var pad = (hi - lo) * 0.12 || entry * 0.001 || 1; lo -= pad; hi += pad; }
      if (!(hi > lo)) return null;
      return {lo: lo, hi: hi, hasRange: hasRange, pct: function (v) { return ((v - lo) / (hi - lo)) * 100; }};
    }
    function positionLane(s) {
      var p = s && s.position;
      var pend = s && s.pending_order;
      var state = p && Number(p.entry) > 0 ? "open" : (pend && Number(pend.entry_ref) > 0 ? "pending" : "");
      if (!state) {
        var c = s && s.last_closed;
        if (!c) return "";
        var cSide = String(c.side || "").toUpperCase(); var cR = c.pnl_r == null ? null : Number(c.pnl_r);
        var cTone = cR == null ? "neutral" : cR >= 0 ? "bull" : "bear";
        var cTxt = "LAST CLOSED · " + cSide + " " + fmt(c.qty, 4) + " · " + String(c.exit_reason || "").toUpperCase() + " · " + fmt(c.entry, 2) + " → " + fmt(c.exit, 2) +
          (cR == null ? "" : " · " + (cR >= 0 ? "+" : "") + cR.toFixed(2) + "R") + (c.exit_ts ? " · " + new Date(c.exit_ts).toLocaleTimeString() : "");
        return '<div class="live-closed-summary" role="status" aria-label="' + esc(cTxt) + '"><span class="badge neutral">LAST CLOSED</span><span class="mono">' + esc(cSide + " " + fmt(c.qty, 4)) + '</span>' +
          '<span class="badge ' + cTone + '">' + esc(String(c.exit_reason || "").toUpperCase()) + '</span>' +
          '<span class="small muted">' + esc(fmt(c.entry, 2) + " → " + fmt(c.exit, 2)) + '</span>' +
          (cR == null ? "" : '<span class="lane-r ' + (cR >= 0 ? "ok" : "bad") + '">' + esc((cR >= 0 ? "+" : "") + cR.toFixed(2) + "R") + '</span>') +
          (c.exit_ts ? '<span class="small muted">' + esc(new Date(c.exit_ts).toLocaleTimeString()) + '</span>' : '') + '</div>';
      }
      var side = String((state === "open" ? p.side : pend.side) || "").toUpperCase();
      var longSide = side === "LONG";
      var qty = Number(state === "open" ? p.qty : pend.qty || 0);
      var otype = state === "pending" ? String(pend.order_type || "market").toLowerCase() : "market";
      var entry = Number(state === "open" ? p.entry : (pend.limit_price != null ? pend.limit_price : pend.entry_ref));
      var sl = Number((state === "open" ? p.stop_loss : pend.stop_loss) || 0);
      var tp = Number((state === "open" ? p.take_profit : pend.take_profit) || 0);
      var mark = Number((state === "open" ? (p.mark_price || s.mark_price) : s.mark_price) || 0);
      var hasMark = isFinite(mark) && mark > 0;
      var g = laneGeometry(entry, sl, tp, hasMark ? mark : 0);
      if (!g) return "";
      var entryPct = g.pct(entry); var markPct = hasMark ? Math.max(0, Math.min(100, g.pct(mark))) : null;
      var entryOn = entryPct >= 0 && entryPct <= 100;
      var tone = state === "pending" ? "pending" : (longSide ? mark >= entry : mark <= entry) ? "ok" : "bad";
      var lowIsSl = sl > 0 && tp > 0 && sl < tp;
      var lowClass = g.hasRange ? (lowIsSl ? "sl" : "tp") : "entry";
      var highClass = g.hasRange ? (lowIsSl ? "tp" : "sl") : "entry";
      var lowLbl = g.hasRange ? (lowIsSl ? "SL " + fmt(sl, 2) : "TP " + fmt(tp, 2)) : "";
      var highLbl = g.hasRange ? (lowIsSl ? "TP " + fmt(tp, 2) : "SL " + fmt(sl, 2)) : "";
      var seg = "";
      if (state === "open" && hasMark && entryOn) {
        var from = Math.min(entryPct, markPct), width = Math.abs(markPct - entryPct);
        seg = '<span class="lane-seg ' + tone + '" style="left:' + from.toFixed(2) + '%;width:' + width.toFixed(2) + '%"></span>';
      }
      var rHtml = "";
      if (state === "open" && hasMark) {
        var origSl = (p.orig_sl != null && isFinite(Number(p.orig_sl)) && Number(p.orig_sl) > 0) ? Number(p.orig_sl) : sl;
        var risk = origSl > 0 ? Math.abs(entry - origSl) : 0;
        if (risk > 1e-12) {
          var rv = longSide ? (mark - entry) / risk : (entry - mark) / risk;
          if (isFinite(rv)) rHtml = '<span class="lane-r ' + (rv >= 0 ? "ok" : "bad") + '">' + (rv >= 0 ? "+" : "") + rv.toFixed(2) + 'R unrl</span>';
        }
      }
      var protHtml = "";
      if (state === "open") {
        var pn = ((s.lifecycle || {}).nodes || {}).protected || {};
        if (pn.state === "done") protHtml = '<span class="badge bull">SL/TP ARMED</span>';
        else if (pn.state === "fail") protHtml = '<span class="badge bear">OCO FAILED</span>';
        else protHtml = '<span class="badge warn">OCO PENDING</span>';
        if (!(sl > 0 && tp > 0)) protHtml = '<span class="badge bear">NO SL/TP</span>';
      } else {
        protHtml = '<span class="badge warn">' + (otype === "limit" ? "AWAITING LIMIT" : "AWAITING FILL") + '</span>';
      }
      var stateBadge = state === "pending" ? badge(otype === "limit" ? "PENDING LIMIT" : "PENDING", "warn") : badge("OPEN", "neutral");
      var markTxt = hasMark ? "mark " + fmt(mark, 2) : "mark unavailable — levels only";
      var planTxt = state === "pending" ? (otype === "limit" ? "limit " : "planned ") : "";
      var expTxt = (state === "pending" && pend.expires_ts) ? '<span class="small muted">expires ' + esc(new Date(pend.expires_ts).toLocaleTimeString()) + '</span>' : '';
      var head = '<div class="live-lane-head">' + stateBadge + '<span class="mono">' + esc(side + " " + fmt(qty, 4) + " · " + planTxt + fmt(entry, 2)) + '</span>' +
        protHtml + expTxt + (hasMark ? '<span class="mono small">' + esc(markTxt) + (s.mark_ts ? " (" + esc(new Date(s.mark_ts).toLocaleTimeString()) + ")" : "") + '</span>' : '<span class="small muted">' + esc(markTxt) + '</span>') + rHtml + '</div>';
      var aria = state.toUpperCase() + (state === "pending" ? " " + otype.toUpperCase() : "") + " " + side + " " + fmt(qty, 4) + " · " + (state === "pending" ? "limit/planned " : "entry ") + fmt(entry, 2) + " · " + markTxt +
        (g.hasRange ? " · SL " + fmt(sl, 2) + " · TP " + fmt(tp, 2) : "") + (protHtml ? " · " + protHtml.replace(/<[^>]+>/g, "") : "");
      return '<div class="live-lane ' + state + '" role="group" aria-label="' + esc(aria) + '" title="' + esc(aria) + '">' + head +
        '<div class="lane-row">' +
          '<span class="lane-lbl ' + lowClass + '">' + esc(lowLbl) + '</span>' +
          '<div class="lane"><div class="lane-track"></div>' + seg +
            (entryOn ? '<span class="lane-dot entry" style="left:' + entryPct.toFixed(2) + '%" title="' + esc((state === "pending" ? "Planned entry " : "Entry ") + fmt(entry, 2)) + '"></span>' : '') +
            (hasMark ? '<span class="lane-dot cur ' + tone + '" style="left:' + markPct.toFixed(2) + '%" title="' + esc("Mark " + fmt(mark, 2)) + '"></span>' : '') +
          '</div>' +
          '<span class="lane-lbl ' + highClass + '">' + esc(highLbl) + '</span>' +
        '</div></div>';
    }
    function renderAccount() {
      var a = accountData || {};
      var rows = [
        ["Live equity (USDT)", a.live_equity_usdt == null ? "—" : "$" + fmt(a.live_equity_usdt, 2)],
        ["Paper equity (USDT)", a.paper_equity_usdt == null ? "—" : "$" + fmt(a.paper_equity_usdt, 2)],
        ["Running", String(a.running || 0) + " / " + symbolList.length + " · live " + (a.live_running || 0) + " · paper " + (a.paper_running || 0) + (a.stopping_symbols && a.stopping_symbols.length ? " · stopping " + a.stopping_symbols.join(",") : "")],
        ["Open risk (sum)", "$" + fmt(a.open_risk_usdt || 0, 2) + (a.pending_risk_usdt ? " + pending $" + fmt(a.pending_risk_usdt, 2) : "")],
        ["Notional (sum)", "$" + fmt(a.notional_usdt || 0, 2)],
        ["Open positions", String(a.open_positions || 0)]
      ];
      document.getElementById("live-account").innerHTML = '<div class="live-account-grid">' + rows.map(function (x) { return '<div class="stat"><span class="label">' + esc(x[0]) + '</span><span class="value mono" style="font-size:17px">' + esc(x[1]) + '</span></div>'; }).join("") + '</div><div class="small muted" style="margin-top:8px">Separate live/paper ledgers · risk is per symbol.</div>';
    }
    function stateLine(s) {
      var running = !!s.running, stopping = !!s.stopping;
      var loop = stopping ? "STOPPING" : running ? "RUNNING" : "STOPPED";
      var pos = s.position ? (String(s.position.side || "").toUpperCase() + " " + fmt(s.position.qty, 4) + " OPEN") : (s.pending_order ? ((String(s.pending_order.side || "").toUpperCase()) + " " + (String(s.pending_order.order_type || "").toLowerCase() === "limit" ? "LIMIT" : "ORDER") + " PENDING") : "FLAT");
      var d = s.last_decision; var sig = d ? (d.action === "enter" ? "ENTER" : "HOLD") : "—";
      return '<div class="live-state-line"><span>loop <b>' + esc(loop) + '</b></span><span>position <b>' + esc(pos) + '</b></span><span>latest signal <b>' + esc(sig) + '</b></span></div>';
    }
    function holdChecks(s) {
      var d = s && s.last_decision; if (!d || d.action !== "hold" || !(d.checks || []).length) return "";
      return strategyChecks(d.checks);
    }
    function renderSection(sym, session) {
      var s = session || {}; var running = !!s.running; var stopping = !!s.stopping; var st = getState(sym);
      var smode = (running || stopping) ? (s.mode === "paper" ? "paper" : "live") : liveMode;
      var isPaper = smode === "paper";
      if (running || stopping) {
        st.risk = s.risk_pct_override != null ? String(s.risk_pct_override) : st.risk;
        st.cap = s.cap_usdt != null ? String(s.cap_usdt) : "";
        if (isPaper && s.equity_usdt != null) st.equity = String(s.equity_usdt);
      }
      var disabled = (running || stopping || s.pending || s.position) ? " disabled" : "";
      var riskErr = riskErrorFor(sym); var capErr = capErrorFor(sym);
      var startDisabled = (running || stopping || s.pending || s.position || !!riskErr || !!capErr || (isPaper ? false : !liveAvailable)) ? " disabled" : "";
      var startTitle = isPaper ? "Start a simulated Paper Live session — no real orders" : (!liveAvailable ? "LIVE not configured — no Binance credentials" : "Start a real-money live session");
      var startLabel = isPaper ? "Start Paper" : "Start Live";
      var stopDisabled = (!(running || stopping)) ? " disabled" : "";
      var stopLabel = isPaper ? "Stop Paper" : "Stop Live";
      var badgeState = stopping ? badgeText("STOPPING", "warn") : running ? badgeText("RUNNING", "bull") : badgeText("STOPPED", "neutral");
      var pos = s.position; var posHtml = pos ? badge(pos.side, pos.side === "LONG" ? "bull" : "bear") + ' <span class="mono">' + fmt(pos.qty, 4) + ' @ ' + fmt(pos.entry, 2) + '</span>' : '<span class="muted">flat</span>';
      var owner = s.owner ? '<span class="mono">' + esc(s.owner) + '</span>' : '<span class="muted">—</span>';
      var pending = s.pending ? '<span class="mono">' + esc(s.pending) + '</span>' : '<span class="muted">—</span>';
      var hasLiveSnap = (running || stopping);
      var eqVal = (hasLiveSnap && s.equity_usdt != null) ? Number(s.equity_usdt).toFixed(2) : "—";
      var eqTs = s.equity_ts ? new Date(s.equity_ts).toLocaleTimeString() : "—";
      var eqInputVal = isPaper ? ((hasLiveSnap && s.equity_usdt != null) ? eqVal : esc(st.equity)) : eqVal;
      var blk = s.blocked || ""; var blkText = blk === "orphan_position" ? "broker position has no ledger owner — protect/close before trading" : blk === "missing_position" ? "ledger open but broker flat — investigate before trading" : blk === "pending" ? "ledger pending order is unresolved — investigate before trading" : blk;
      var alertHtml = "";
      if (blk && blk !== "open") alertHtml += '<div class="notice bad" role="alert" style="margin:8px 0"><b>Trading blocked: ' + esc(blk) + '</b> — ' + esc(blkText) + '</div>';
      if (!running && !stopping && pos) alertHtml += '<div class="notice bad" role="alert" style="margin:8px 0"><b>Loop stopped — ' + (isPaper ? 'paper position still open' : 'position still open') + '</b> ' + esc(pos.side) + ' ' + esc(fmt(pos.qty, 4)) + ' @ ' + esc(fmt(pos.entry, 2)) + '. ' + (isPaper ? 'Paper ledger still holds it; this loop is not managing it.' : 'SL/TP/OCO remain on exchange; this loop is not managing it.') + '</div>';
      if (!running && !stopping && s.pending) alertHtml += '<div class="notice bad" role="alert" style="margin:8px 0"><b>Loop stopped — pending order still unresolved</b> <span class="mono">' + esc(s.pending) + '</span>. ' + (isPaper ? 'Paper ledger still holds it; this loop is not managing it.' : 'Check Binance / reconcile before starting again.') + '</div>';
      if (s.last_error) alertHtml += '<div class="notice warn" role="alert" style="margin:8px 0"><b>last_error</b> ' + esc(s.last_error) + '</div>';
      var lc0 = s.lifecycle; var oldClosed = !!(s.started_ts && lc0 && lc0.state === "closed" && lc0.nodes && lc0.nodes.closed && lc0.nodes.closed.ts && lc0.nodes.closed.ts < s.started_ts);
      var sessionClosed = s.ledger_closed != null && s.ledger_closed !== undefined ? (oldClosed ? 0 : s.ledger_closed) : (oldClosed ? 0 : 0);
      var eqLabel = isPaper ? "Paper equity (USDT) · fixed" : "Realtime equity (USDT) · read-only";
      var eqAttrs = "";
      var eqReadonly = " readonly";
      var eqHelp = isPaper ? 'Default 1000 · risk base = cap if set, else 1000.' : ('as of ' + esc(eqTs) + ' · Start / each cycle' + (s.equity_error ? ' · <span style="color:#e07a7a">' + esc(s.equity_error) + '</span>' : ''));
      var stratMode = (running || stopping) ? (s.strategy_mode || st.strategy || "llm") : (st.strategy || "llm");
      var pipeHtml = stratMode === "llm"
        ? '<div class="strat-pipe" title="Active LLM execution workflow"><span class="sp-dot' + (running ? '' : ' idle') + '"></span><span class="sp-step">1h Bar</span><span class="sp-sep">→</span><span class="sp-step">Light Gate</span><span class="sp-sep">→</span><span class="sp-step">TimesFM</span><span class="sp-sep">→</span><span class="sp-step hi">LLM</span><span class="sp-sep">→</span><span class="sp-step">Hard Guard</span><span class="sp-sep">→</span><span class="sp-step">Limit+OCO</span></div>'
        : '<div class="strat-pipe" title="Active deterministic rules workflow"><span class="sp-dot' + (running ? '' : ' idle') + '"></span><span class="sp-step">15m Bar</span><span class="sp-sep">→</span><span class="sp-step">Observation</span><span class="sp-sep">→</span><span class="sp-step hi">Python Rules</span><span class="sp-sep">→</span><span class="sp-step">Order</span></div>';
      var html = '<section class="card live-symbol-card mode-' + esc(smode) + '" data-live-section="' + esc(sym) + '">' +
        '<div class="live-symbol-head"><h3 class="mono">' + esc(sym) + '</h3>' + modePill(smode) + badgeState +
          (s.run_id ? '<span class="small muted mono">run ' + esc(s.run_id) + '</span>' : '') + '<span class="spacer"></span>' +
          '<button type="button" class="btn ' + (isPaper ? 'primary' : 'danger') + ' sm" data-live-action="start" data-symbol="' + esc(sym) + '"' + startDisabled + ' title="' + esc(startTitle) + '">' + esc(startLabel) + '</button>' +
          '<button type="button" class="btn danger sm" data-live-action="stop" data-symbol="' + esc(sym) + '"' + stopDisabled + '>' + esc(stopLabel) + '</button></div>' +
        pipeHtml +
        stateLine(Object.assign({}, s, {mode: smode})) + '<div class="live-meta"><span>cycles <b class="mono">' + esc(s.cycles || 0) + '</b></span><span>last cycle <b class="mono">' + esc(s.last_cycle_ts ? fmtTs(s.last_cycle_ts) : "—") + '</b></span>' +
          '<span>owner ' + owner + '</span><span>pending ' + pending + '</span><span>position ' + posHtml + '</span>' +
          '<span>closed <b class="mono">' + esc(sessionClosed) + '</b></span></div>' +
        alertHtml + positionLane(s) + decisionStrip(s) + holdChecks(s) + lifecycleHtml(s.lifecycle, s) +
        '<div class="live-fields">' +
          '<div class="field tight"><label class="lbl">Strategy</label><input class="input" value="LLM Strategy (1h Gate + One-Shot)" readonly tabindex="-1" title="1h Macro Bar → Light Gate → TimesFM → Gemini Flash → Hard Guard → 15s One-Shot ExitPolicy"></div>' +
          '<div class="field tight"><label class="lbl" for="live-risk-' + esc(sym) + '">Risk %</label><input class="input" id="live-risk-' + esc(sym) + '" data-live-input="risk" data-symbol="' + esc(sym) + '" type="number" min="0.1" max="100" step="0.1" value="' + esc(st.risk) + '" placeholder="1.0" inputmode="decimal" title="One decimal place, >0 and <=100. Blank = 1% default."' + disabled + '><div class="live-risk-error" data-live-risk-error="' + esc(sym) + '">' + esc(riskErr) + '</div></div>' +
          '<div class="field tight"><label class="lbl" for="live-cap-' + esc(sym) + '">Cap USDT <span class="info-tip" title="Optional: blank = no cap (risk base = equity). Enter e.g. 500 to cap both risk base and max notional.">?</span></label><input class="input" id="live-cap-' + esc(sym) + '" data-live-input="cap" data-symbol="' + esc(sym) + '" type="number" min="0.01" step="0.01" value="' + esc(st.cap) + '" placeholder="blank = equity" title="Optional: blank = no cap → risk base = equity."' + disabled + '><div class="live-risk-error" data-live-cap-error="' + esc(sym) + '">' + esc(capErr) + '</div></div>' +
          '<div class="field tight"><label class="lbl" for="live-equity-' + esc(sym) + '">' + esc(isPaper ? "Paper Equity (USDT)" : "Realtime Equity (USDT)") + ' <span class="info-tip" title="' + esc(isPaper ? 'Simulated paper equity ($1000 default). No Binance account is read.' : 'Read-only Binance Cross Margin equity fetched at Start and each cycle.') + '">?</span></label><div class="row live-equity-row" style="gap:6px;flex-wrap:nowrap"><input class="input" id="live-equity-' + esc(sym) + '" data-live-equity="' + esc(sym) + '" value="' + esc(eqInputVal) + '" placeholder="' + (isPaper ? "1000" : "—") + '"' + eqReadonly + eqAttrs + '></div><div class="live-risk-error" data-live-equity-error="' + esc(sym) + '"></div></div>' +
        '</div>' +
        '<div class="live-preview" data-live-preview="' + esc(sym) + '"><div class="live-preview-empty">' + (isPaper ? 'Start Paper to preview simulated size.' : 'Start Live to fetch realtime equity & preview size.') + '</div></div>' +
      '</section>';
      return html;
    }
    async function preview(sym, force) {
      var box = document.querySelector('[data-live-preview="' + sym + '"]'); if (!box) return;
      var isPaper = isPaperMode(sym);
      var err = riskErrorFor(sym); var capErr = capErrorFor(sym);
      var errEl = document.querySelector('[data-live-risk-error="' + sym + '"]'); if (errEl) errEl.textContent = err;
      var capEl = document.querySelector('[data-live-cap-error="' + sym + '"]'); if (capEl) capEl.textContent = capErr;
      var eqErrEl = document.querySelector('[data-live-equity-error="' + sym + '"]'); if (eqErrEl) eqErrEl.textContent = "";
      if (err || capErr) { delete previewCache[sym]; box.innerHTML = '<div class="live-preview-empty">Size preview: fix Risk % / Cap first.</div>'; return; }
      if (!isPaper && !liveAvailable) { delete previewCache[sym]; box.innerHTML = '<div class="live-preview-empty">LIVE not configured — add Binance Spot Margin Cross credentials to .env, then restart. Paper Live still works.</div>'; return; }
      var st = getState(sym); var risk = st.risk === "" ? 1.0 : Number(st.risk); var cap = st.cap === "" ? null : Number(st.cap);
      var sess = (window.__liveSessions || {})[sym] || {};
      var stratMode = (sess.running || sess.stopping) ? (sess.strategy_mode || st.strategy || "llm") : (st.strategy || "llm");
      var eqEl = document.querySelector('[data-live-equity="' + sym + '"]');
      var eqVal = eqEl && eqEl.value !== "—" && eqEl.value !== "" ? Number(eqEl.value) : null;
      if (isPaper && (eqVal == null || !isFinite(eqVal) || eqVal <= 0)) { delete previewCache[sym]; box.innerHTML = '<div class="live-preview-empty">Set Paper equity to preview simulated size.</div>'; return; }
      if (!isPaper && cap == null && eqVal == null) { delete previewCache[sym]; box.innerHTML = '<div class="live-preview-empty">Start Live to fetch realtime equity & preview size.</div>'; return; }
      var decRef = (sess.last_decision && sess.last_decision.decision_ref) || "";
      var pKey = [isPaper ? "paper" : "live", stratMode, risk, cap, eqVal, decRef, liveAvailable].join("|");
      if (!force && previewCache[sym] && previewCache[sym].key === pKey) {
        box.innerHTML = previewCache[sym].html;
        return;
      }
      try {
        var eqParam = (eqVal != null && isFinite(eqVal)) ? "&balance_usdt=" + encodeURIComponent(eqVal) : "";
        var modeParam = "&mode=" + (isPaper ? "paper" : "live");
        var d = await api("/api/live/preflight?symbol=" + encodeURIComponent(sym) + modeParam + "&strategy_mode=" + encodeURIComponent(stratMode) + (risk != null ? "&risk_pct=" + risk : "") + (cap != null ? "&cap_usdt=" + cap : "") + eqParam);
        if (!isPaper && d && d.equity_source === "binance" && d.risk_base_usdt != null) { var eqEl2 = document.querySelector('[data-live-equity="' + sym + '"]'); if (eqEl2) eqEl2.value = Number(d.risk_base_usdt).toFixed(2); }
        var rendered = previewText(d);
        previewCache[sym] = { key: pKey, html: rendered };
        box.innerHTML = rendered;
      } catch (e) { delete previewCache[sym]; box.innerHTML = '<div class="live-preview-empty">Size preview failed: ' + esc(e.message) + '</div>'; }
    }
    function renderModeBar(d) {
      var bar = document.getElementById("live-mode-bar"); if (!bar) return;
      var liveS = d.live_sessions || {}, paperS = d.paper_sessions || {};
      var liveRun = Object.keys(liveS).filter(function (k) { var x = liveS[k]; return x.running || x.stopping || x.pending || x.position; });
      var paperRun = Object.keys(paperS).filter(function (k) { var x = paperS[k]; return x.running || x.stopping || x.pending || x.position; });
      var anyRun = paperRun.length > 0 || liveRun.length > 0;
      var hint = anyRun ? "Resolve running sessions / pending orders / open positions before switching mode." : (liveMode === "paper"
        ? "Simulated fills · same analysis & sizing · no real orders."
        : (!liveAvailable ? "Binance credentials missing — Paper Live works." : "Real Binance orders."));
      var lockAttr = anyRun ? ' disabled title="Resolve running sessions / pending / open positions before switching mode"' : "";
      bar.innerHTML = '<div class="exec-segmented" role="tablist" aria-label="Execution mode">' +
          '<button type="button" role="tab" aria-selected="' + (liveMode === "paper") + '" class="exec-seg paper' + (liveMode === "paper" ? " active" : "") + '" data-exec-mode="paper"' + lockAttr + '><span class="exec-seg-title">Paper Live</span></button>' +
          '<button type="button" role="tab" aria-selected="' + (liveMode === "live") + '" class="exec-seg live' + (liveMode === "live" ? " active" : "") + '" data-exec-mode="live"' + lockAttr + '><span class="exec-seg-title">Live</span></button>' +
        '</div><div class="live-mode-hint">' + esc(hint) + '</div>';
      document.querySelectorAll("#live-mode-bar [data-exec-mode]").forEach(function (b) { b.onclick = function () { setLiveMode(b.getAttribute("data-exec-mode")); }; });
      var note = document.getElementById("live-mode-note");
      if (note) {
        var bits = [];
        if (paperRun.length) bits.push("Paper: " + esc(paperRun.join(", ")));
        if (liveRun.length) bits.push("Live: " + esc(liveRun.join(", ")));
        note.innerHTML = bits.length ? ('<span>Attention <span class="mono">' + bits.join(" · ") + '</span> — resolve running/pending/open before switching mode.</span>') : "";
      }
    }
    async function setLiveMode(m) {
      var any = Object.keys(window.__liveSessions || {}).some(function (k) { var x = window.__liveSessions[k] || {}; return x.running || x.stopping || x.pending || x.position; });
      if (any) return;
      m = m === "live" ? "live" : "paper";
      if (m === liveMode) return;
      liveMode = m;
      try { localStorage.setItem(MODE_KEY, m); } catch (e) {}
      await load();
    }
    async function load() {
      var d = await api("/api/live");
      liveAvailable = !!d.available; accountData = d.account || {};
      var _liveRun = Object.keys(d.live_sessions || {}).some(function (k) { var x = d.live_sessions[k] || {}; return x.running || x.stopping || x.pending || x.position; });
      var _paperRun = Object.keys(d.paper_sessions || {}).some(function (k) { var x = d.paper_sessions[k] || {}; return x.running || x.stopping || x.pending || x.position; });
      if (_liveRun && !_paperRun) liveMode = "live";
      else if (_paperRun && !_liveRun) liveMode = "paper";
      renderModeBar(d);
      document.getElementById("v2-banner").innerHTML = "";
      var upd = document.getElementById("live-updated"); if (upd) { upd.textContent = "status refreshed " + new Date().toLocaleTimeString() + " · auto 15s"; upd.title = "Client-side time of the last successful /api/live load. Auto-refreshes every 15s while the page is visible; pauses when hidden or while editing inputs. This is a UI freshness marker, not a decision cycle or exchange time."; }
      var sessions = d.sessions || {}; symbolList = d.symbols || []; window.__liveSessions = sessions;
      symbolList.forEach(function (sym) { var x = sessions[sym]; if (x) { var st = getState(sym); if (x.risk_pct_override != null) st.risk = String(x.risk_pct_override); if (x.cap_usdt != null) st.cap = String(x.cap_usdt); if (x.mode === "paper" && x.equity_usdt != null) st.equity = String(x.equity_usdt); if (x.strategy_mode) st.strategy = String(x.strategy_mode); } });
      var visible = {}; Object.keys(sessions).forEach(function (k) { var x = sessions[k] || {}; if (x.running || x.stopping || (x.mode || "live") === liveMode) visible[k] = x; });
      document.getElementById("live-sections").innerHTML = symbolList.map(function (sym) { return renderSection(sym, visible[sym]); }).join("") || '<div class="card"><div class="empty">No symbols.</div></div>';
      renderAccount();
      try {
        var a = await api("/api/audits?basis=actual&limit=8");
        document.getElementById("live2-actual").innerHTML = (a.rows || []).map(function (r) { return '<tr><td class="mono" data-label="Time">' + esc(fmtTs(r.exit_ts || r.ts)) + '</td><td class="mono" data-label="Symbol">' + esc(r.symbol) + '</td><td class="mono" data-label="Release">' + esc(r.release || "—") + '</td><td data-label="Side">' + sideBadge(r.side) + '</td><td data-label="Outcome">' + outcomeBadge(r.exit_reason) + '</td><td class="num mono" data-label="R">' + rowNum(r.pnl_r) + '</td><td data-label="Basis">' + actualBadge(r) + '</td></tr>'; }).join("") || '<tr><td colspan="7" class="muted">No actual audits yet.</td></tr>';
      } catch (e) { /* keep */ }
      await Promise.all(symbolList.map(function (sym) { return preview(sym, false); }));
    }
    async function startSymbol(sym) {
      var isPaper = liveMode === "paper";
      var err = riskErrorFor(sym); var capErr = capErrorFor(sym);
      if (err || capErr) { alert("Fix inputs first: " + (err || capErr)); return; }
      var st = getState(sym); var risk = st.risk === "" ? 1.0 : Number(st.risk); var cap = st.cap === "" ? null : Number(st.cap); var strat = st.strategy === "python" ? "python" : "llm";
      if (isPaper) {
        var eq = 1000;
        if (!window.confirm("START PAPER LIVE for " + sym + " (" + strat.toUpperCase() + ")?\nSame live analysis/decision/risk sizing; simulated fills only; no Binance orders.\nPaper equity $" + eq + "; cap " + (cap == null ? "none (risk base = paper equity)" : "$" + cap) + "; risk " + (risk == null ? "1" : risk) + "% of risk base; separate paper ledger.")) return;
        try { await api("/api/live/start?symbol=" + encodeURIComponent(sym) + "&mode=paper&strategy_mode=" + encodeURIComponent(strat) + (risk != null ? "&risk_pct=" + risk : "") + (cap != null ? "&cap_usdt=" + cap : "") + "&equity_usdt=" + eq, {method: "POST"}); await load(); } catch (e) { alert("Paper start failed: " + e.message); }
      } else {
        if (!liveAvailable) { alert("LIVE not configured — use Paper Live instead."); return; }
        if (!window.confirm("START REAL-MONEY LIVE for " + sym + " (" + strat.toUpperCase() + ")?\nBinance Spot Margin Cross; cap " + (cap == null ? "none (risk base = realtime equity)" : "$" + cap) + "; risk " + (risk == null ? "1" : risk) + "% of risk base; no daily-loss halt.\nReal orders will be sent by the live loop after you confirm.")) return;
        try { await api("/api/live/start?symbol=" + encodeURIComponent(sym) + "&mode=live&strategy_mode=" + encodeURIComponent(strat) + (risk != null ? "&risk_pct=" + risk : "") + (cap != null ? "&cap_usdt=" + cap : ""), {method: "POST"}); await load(); } catch (e) { alert("Start failed: " + e.message); }
      }
    }
    async function stopSymbol(sym) {
      var x = (window.__liveSessions || {})[sym] || {}; var isPaper = (x.mode || liveMode) === "paper";
      if (isPaper) {
        if (!window.confirm("Stop Paper Live loop for " + sym + "?\nPaper position/pending is NOT auto-closed; paper ledger remains. No real orders are affected.")) return;
      } else {
        if (!window.confirm("Stop live loop for " + sym + "?\nExisting positions are NOT auto-closed; SL/TP/OCO remain on Binance.\nA pending order may remain open — check Binance / reconcile before starting again.")) return;
      }
      try { await api("/api/live/stop?symbol=" + encodeURIComponent(sym), {method: "POST"}); await load(); } catch (e) { alert("Stop failed: " + e.message); }
    }
    var sectionsEl = document.getElementById("live-sections");
    sectionsEl.addEventListener("click", function (ev) {
      var b = ev.target.closest ? ev.target.closest("[data-live-action]") : null; if (!b) return;
      var sym = b.getAttribute("data-symbol"); var act = b.getAttribute("data-live-action");
      if (act === "start") startSymbol(sym);
      else if (act === "stop") stopSymbol(sym);
    });
    sectionsEl.addEventListener("input", function (ev) {
      var t = ev.target; var kind = t.getAttribute ? t.getAttribute("data-live-input") : null; if (!kind) return;
      var sym = t.getAttribute("data-symbol"); var st = getState(sym); st[kind] = t.value;
      var errEl = document.querySelector('[data-live-risk-error="' + sym + '"]'); if (errEl) errEl.textContent = riskErrorFor(sym);
      var capEl = document.querySelector('[data-live-cap-error="' + sym + '"]'); if (capEl) capEl.textContent = capErrorFor(sym);
      var startBtn = document.querySelector('[data-live-action="start"][data-symbol="' + sym + '"]');
      if (startBtn) {
        var ss = (window.__liveSessions || {})[sym] || {}; var sm = (ss.running || ss.stopping) ? (ss.mode === "paper" ? "paper" : "live") : liveMode;
        startBtn.disabled = !!(ss.running || ss.stopping || ss.pending || ss.position) || !!riskErrorFor(sym) || !!capErrorFor(sym) || (sm === "paper" ? false : (!liveAvailable));
      }
      clearTimeout(t._previewTimer); t._previewTimer = setTimeout(function () { preview(sym, true); }, 300);
    });
    sectionsEl.addEventListener("change", function (ev) {
      var t = ev.target; var kind = t.getAttribute ? t.getAttribute("data-live-input") : null; if (!kind) return;
      var sym = t.getAttribute("data-symbol"); getState(sym)[kind] = t.value;
      if (kind === "strategy") load();
    });
    try { await load(); } catch (e) { document.getElementById("v2-banner").innerHTML = '<div class="notice bad">Load failed: ' + esc(e.message) + ' — retrying…</div>'; }
    async function pollLive() {
      if (document.hidden || livePollInFlight) return;
      var a = document.activeElement; if (a && /^(INPUT|SELECT|TEXTAREA)$/.test(a.tagName)) return; // don't wipe while editing risk/cap
      livePollInFlight = true;
      try { await load(); } catch (e) { var u = document.getElementById("live-updated"); if (u) u.textContent = "update failed: " + e.message; }
      finally { livePollInFlight = false; }
    }
    window.__livePoll = setInterval(pollLive, 15000);
  }

  async function initLogs() {
    var autoTimer = null, activeComp = "", page = 0, pageSize = 100, qTimer = null, logsInFlight = false;
    try { var b = await api("/api/bindings"); window.__knownSymbols = (b && b.symbols) || []; } catch (e) { window.__knownSymbols = []; }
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
    async function load(isAuto) {
      if (isAuto && (document.hidden || logsInFlight)) return;
      logsInFlight = true;
      try {
        var winMin = Number((document.getElementById("lg-window") || {}).value || 1440);
        var d = await api("/api/logs?limit=20000&window=" + encodeURIComponent(winMin));
        var all = d.logs || []; var win = winMin * 60000;
        var now = Date.now();
        var inWin = all.filter(function (r) { return parseLog(r) >= now - win; });
        var symbols = {};
        (window.__knownSymbols || []).forEach(function (s) { symbols[s] = 1; });
        inWin.forEach(function (r) { if (r.symbol) symbols[String(r.symbol).toUpperCase()] = 1; });
        var symSel = document.getElementById("lg-symbol");
        if (symSel) {
          var existing = {};
          Array.prototype.forEach.call(symSel.options, function (o) { existing[o.value] = 1; });
          Object.keys(symbols).sort().forEach(function (s) { if (!existing[s]) { var o = document.createElement("option"); o.value = s; o.textContent = s; symSel.appendChild(o); } });
        }
        var comps = {}; inWin.forEach(function (r) { comps[r.component || "—"] = (comps[r.component || "—"] || 0) + 1; });
        var chips = document.getElementById("lg-chips");
        chips.innerHTML = '<button class="chip" data-comp="">All ' + inWin.length + '</button>' + Object.keys(comps).sort().map(function (c) { return '<button class="chip' + (activeComp === c ? " on" : "") + '" data-comp="' + esc(c) + '">' + esc(c) + ' ' + comps[c] + '</button>'; }).join("");
        chips.querySelectorAll("button[data-comp]").forEach(function (b) { b.onclick = function () { activeComp = b.getAttribute("data-comp") || ""; page = 0; load(false); }; });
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
          return '<tr><td class="mono" data-label="Time">' + esc(fmtTs(parseLog(r))) + '</td><td data-label="Level">' + levelBadge(r.level) + '</td><td data-label="Component"><span class="badge neutral">' + esc(r.component || "—") + '</span></td><td class="mono" data-label="Symbol">' + esc(r.symbol || "—") + '</td><td data-label="Event">' + esc(r.event || "—") + '</td><td class="mono small" data-label="Flow / Run">' + esc(flow) + '</td><td data-label="Message" style="white-space:normal;line-height:1.5">' + esc(logMsg(r).slice(0, 420)) + '</td></tr>';
        }).join("") : '<tr><td colspan="7" class="muted" style="padding:24px;text-align:center">No events in this window/filter.</td></tr>';
        renderPager(rows.length);
      } finally {
        logsInFlight = false;
      }
    }
    document.getElementById("lg-refresh").onclick = function () { load(false); };
    function resetAndLoad() { page = 0; load(false); }
    ["lg-window", "lg-level", "lg-symbol"].forEach(function (id) { document.getElementById(id).onchange = resetAndLoad; });
    document.getElementById("lg-q").oninput = function () { page = 0; clearTimeout(qTimer); qTimer = setTimeout(function () { load(false); }, 180); };
    document.getElementById("lg-auto").onchange = function () {
      var checked = document.getElementById("lg-auto").checked;
      if (checked) {
        if (!autoTimer) autoTimer = setInterval(function () { load(true); }, 10000);
        load(false);
      } else if (autoTimer) {
        clearInterval(autoTimer);
        autoTimer = null;
      }
    };
    await load(false);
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
