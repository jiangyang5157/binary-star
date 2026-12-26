/* Dashboard v2 shared core utilities, formatting, badges, API client & error reporter. */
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

  window.BSDash = {
    reportClientError: reportClientError,
    esc: esc, fmtTs: fmtTs, fmt: fmt, fmtFileTs: fmtFileTs, rowNum: rowNum,
    badge: badge, sideBadge: sideBadge, actionBadge: actionBadge,
    isLlmLive: isLlmLive, sourceBadge: sourceBadge, outcomeBadge: outcomeBadge,
    actualBadge: actualBadge, api: api, banner: banner, bindingsHtml: bindingsHtml,
    decisionRows: decisionRows, decisionTable: decisionTable,
    auditRows: auditRows, auditTable: auditTable, tableRows: tableRows,
    humanizeCode: humanizeCode, evidenceLabel: evidenceLabel,
    keyEvidence: keyEvidence, strategyChecks: strategyChecks,
  };
  window.BSDashPages = window.BSDashPages || {};
})();
