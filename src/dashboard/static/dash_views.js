/* Dashboard v2 page controllers: Overview, Decisions, Audits. */
(function () {
  "use strict";
  var C = window.BSDash || {};
  var esc = C.esc, fmtTs = C.fmtTs, fmt = C.fmt, fmtFileTs = C.fmtFileTs, rowNum = C.rowNum,
      badge = C.badge, sideBadge = C.sideBadge, actionBadge = C.actionBadge,
      isLlmLive = C.isLlmLive, sourceBadge = C.sourceBadge, outcomeBadge = C.outcomeBadge,
      actualBadge = C.actualBadge, api = C.api, banner = C.banner, bindingsHtml = C.bindingsHtml,
      decisionRows = C.decisionRows, decisionTable = C.decisionTable,
      auditRows = C.auditRows, auditTable = C.auditTable, tableRows = C.tableRows;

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


  window.BSDashPages = window.BSDashPages || {};
  window.BSDashPages.overview = initOverview;
  window.BSDashPages.decisions = initDecisions;
  window.BSDashPages.audits = initAudits;
})();
