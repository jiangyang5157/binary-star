/* Dashboard v2 page controllers: Decisions, Audits. (Overview lives in dash_overview.js.) */
(function () {
  "use strict";
  var C = window.BSDash || {};
  var esc = C.esc, fmtTs = C.fmtTs, fmt = C.fmt, fmtFileTs = C.fmtFileTs, rowNum = C.rowNum,
      badge = C.badge, sideBadge = C.sideBadge, actionBadge = C.actionBadge,
      isLlmLive = C.isLlmLive, sourceBadge = C.sourceBadge, outcomeBadge = C.outcomeBadge,
      actualBadge = C.actualBadge, api = C.api, banner = C.banner, bindingsHtml = C.bindingsHtml,
      decisionRows = C.decisionRows, decisionTable = C.decisionTable,
      auditRows = C.auditRows, auditTable = C.auditTable, tableRows = C.tableRows,
      humanizeCode = C.humanizeCode, strategyChecks = C.strategyChecks;

    function llmDecisionDetail(d) {
      var ll = d.llm || {}, s = ll.sizing || {}, v = ll.validation || {};
      var hg = d.hard_guard || ll.hard_guard || {};
      var sub = ll.submission, f = ll.facts || {};
      var src = String(ll.source_action || d.source_action || d.action || "").toUpperCase();
      var isMarket = src === "MARKET";
      var isOrder = src === "LIMIT" || isMarket;
      var oi = (d.selected && d.selected.order_intent) || {};
      var m = ll.model || {};
      var modelTxt = (m.id || d.strategy || "—") + (m.fallback_used ? (" (fallback from " + (m.primary_id || "primary") + ")") : "");
      var k = [
        ["Status", ll.status || "—"],
        ["Model", ll.is_chat_manual ? "chat manual" : modelTxt],
        ["Source", ll.is_live_loop ? "LLM live" : (ll.is_chat_manual ? "Chat manual" : "API single-run")],
        ["Confidence", ll.decision && ll.decision.confidence != null ? fmt(ll.decision.confidence, 2) : "—"],
        ["Reference", fmt(ll.reference_price, 2)],
        ["Account Cap / Risk", ll.account_sizing ? ("$" + fmt(ll.account_sizing.cap_usdt != null ? ll.account_sizing.cap_usdt : ll.account_sizing.cap, 0) + " · " + fmt(ll.account_sizing.risk_pct, 2) + "%") : "—"],
        ["RR Gross / Net", f.applicable ? (fmt(f.rr_gross, 2) + " / " + (f.rr_net != null ? fmt(f.rr_net, 2) : "—")) : "—"],
        ["Hard Guard", hg.allowed === true ? "PASS" : (hg.allowed === false ? "BLOCKED" : "—")]
      ];
      var html = '<div class="row wrap" style="margin-bottom:10px">' + badge(d.symbol, "neutral") +
        badge(src, isOrder ? "gold" : "neutral") + (isOrder ? sideBadge(d.side) : "") +
        sourceBadge(d.source_stage, d) +
        (ll.decision && ll.decision.confidence != null
          ? ' <span class="badge neutral" title="LLM self-reported; record only, not used in sizing">confidence ' +
            esc(fmt(ll.decision.confidence, 2)) + "</span>" : "") + '</div>';
      html += '<div class="small muted" style="margin-bottom:10px">run ' + esc(ll.run_id || "") +
        ' · ' + esc(fmtTs(d.ts)) + ' · ' +
        esc(ll.is_chat_manual ? "chat manual · model unknown" : modelTxt) + '</div>';
      html += '<div class="grid grid-4" style="margin-bottom:12px">' + k.map(function (x) {
        return '<div class="stat"><span class="label">' + esc(x[0]) + '</span><span class="value" style="font-size:13px">' + esc(x[1]) + '</span></div>';
      }).join("") + '</div>';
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
        html += '<div class="notice ok" style="margin-top:12px">Python validation 通过</div>';
      }
      if (hg && hg.allowed === false && (hg.blocks || []).length) {
        html += '<div class="notice warn" style="margin-top:8px"><b>Hard Guard 拦截（强制 HOLD）</b><ul><li>' +
          hg.blocks.map(esc).join("</li><li>") + '</li></ul></div>';
      } else if (hg && hg.allowed === true && (src === "LIMIT" || src === "MARKET")) {
        html += '<div class="notice ok" style="margin-top:8px">Hard Guard 通过' +
          (f.rr_net != null ? ' · rr_net ' + esc(fmt(f.rr_net, 2)) : '') +
          (f.fee_r_estimate != null ? ' · fee_r ' + esc(fmt(f.fee_r_estimate, 3)) + 'R' : '') + '</div>';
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
      var auditUrl = "/audits?symbol=" + encodeURIComponent(d.symbol || "") + (d.key ? "&key=" + encodeURIComponent(d.key) : "");
      html += '<div class="small muted row wrap" style="margin-top:10px;gap:14px"><a href="' + auditUrl + '">View in Audits →</a><a href="/tools#llm-strategy-run">Open LLM single-run</a></div>';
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
    var decReqId = 0;
    async function load() {
      var myId = ++decReqId;
      var sym = document.getElementById("d2-symbol").value; var act = document.getElementById("d2-action").value;
      var src = document.getElementById("d2-source").value;
      var q = "?limit=" + limit + "&offset=" + offset + (sym ? "&symbol=" + encodeURIComponent(sym) : "") + (act ? "&action=" + encodeURIComponent(act) : "") + (src ? "&source=" + encodeURIComponent(src) : "");
      try {
        var d = await api("/api/decisions" + q);
        if (myId !== decReqId) return;
        total = d.total;
        var bEl = document.getElementById("v2-banner");
        if (bEl) bEl.innerHTML = "";
        if (offset >= total && total > 0) { offset = Math.max(0, Math.floor((total - 1) / limit) * limit); return load(); }
        var sel = document.getElementById("d2-symbol");
        var existing = {};
        Array.prototype.forEach.call(sel.options, function (o) { existing[o.value] = 1; });
        (d.symbols || []).forEach(function (s) {
          if (!existing[s]) {
            var o = document.createElement("option"); o.value = s; o.textContent = s; sel.appendChild(o);
            existing[s] = 1;
          }
        });
        var c = d.counts || {};
        var hasFilter = !!(sym || act || (src && src !== "all"));
        document.getElementById("d2-count").textContent = hasFilter ? (d.total + " filtered / " + (c.all != null ? c.all : d.total) + " total · " + (c.enter != null ? c.enter + " ENTER · " + c.hold + " HOLD" : "")) : ((c.enter != null ? c.enter + " ENTER · " + c.hold + " HOLD · " : "") + d.total + " total");
        document.getElementById("d2-body").innerHTML = decisionRows(d.rows || [], true, true);
        renderPager((d.rows || []).length);
        document.querySelectorAll("#d2-body tr[data-dec]").forEach(function (tr) {
          tr.onclick = function () {
            document.querySelectorAll("#d2-body tr.is-selected").forEach(function (x) { if (x.classList) x.classList.remove("is-selected"); });
            if (tr.classList) tr.classList.add("is-selected");
            var a = tr.getAttribute("data-dec").split("|");
            Promise.resolve(showDecision(a[0], a[1])).then(function () {
              var det = document.getElementById("d2-detail");
              if (det && det.scrollIntoView) det.scrollIntoView({behavior: "smooth", block: "nearest"});
            });
          };
        });
      } catch (e) {
        banner("v2-banner", "Load failed: " + (e && e.message ? e.message : String(e)), "warn");
      }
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
        html += '<div class="section-head"><h2>Candidates</h2><span class="hint">priority order</span></div>' + '<div class="table-wrap"><table class="table"><thead><tr><th>#</th><th>Release</th><th class="num">Priority</th><th>Action</th><th>Side</th><th>Entry</th><th>SL</th><th>TP</th><th>Suppressed</th></tr></thead><tbody>' + (d.candidates || []).map(function (c, i) { var dd = c.decision || {}; var oi = dd.order_intent || {}; return '<tr><td data-label="#">' + (i + 1) + '</td><td class="mono" data-label="Release">' + esc(c.release) + '</td><td class="num" data-label="Priority">' + esc(c.priority == null ? "—" : c.priority) + '</td><td data-label="Action">' + actionBadge(dd.action || "hold") + '</td><td data-label="Side">' + esc(dd.side || "—") + '</td><td class="mono" data-label="Entry">' + fmt(oi.entry, 2) + '</td><td class="mono" data-label="SL">' + fmt(oi.stop_loss, 2) + '</td><td class="mono" data-label="TP">' + fmt(oi.take_profit, 2) + '</td><td data-label="Suppressed">' + ((d.suppressed_by_priority || []).indexOf(c.release) >= 0 ? badge("by priority", "warn") : "—") + '</td></tr>'; }).join("") + '</tbody></table></div>';
        html += strategyChecks(d.candidates || []);
        html += '<div class="section-head"><h2>Outcome audit</h2></div>' + (audit ? '<div class="notice ' + ((audit.exit_reason === "tp" || audit.exit_reason === "be") ? "" : "warn") + '">' + outcomeBadge(audit.exit_reason) + ' <span class="mono">' + rowNum(audit.pnl_r) + 'R</span> · ' + esc(audit.basis || "") + (audit.counterfactual ? " · counterfactual" : "") + '</div>' : '<div class="empty">No resolved outcome audit for this decision yet.</div>');
        html += '<details class="fold" style="margin-top:12px"><summary>Debug / keys (collapsed — for log correlation)</summary><div class="small muted" style="margin:6px 0">Only for troubleshooting: copy the source key / decision key into Logs search or <code>scripts/log_query.py</code>; no API credentials. Collapsed by default so normal review stays clean.</div><pre class="raw">' + esc(JSON.stringify({symbol: sym, key: key, ts: d.ts, source_stage: d.source_stage, action: d.action, release: d.release, selected: sel, audit: audit ? {exit_reason: audit.exit_reason, pnl_r: audit.pnl_r, basis: audit.basis, counterfactual: audit.counterfactual} : null, source_payload: d.source_payload}, null, 2)) + '</pre></details>';
        box.innerHTML = html;
      } catch (e) { box.innerHTML = '<div class="notice warn">Load failed: ' + esc(e.message) + '</div>'; }
    }
    var onFilt = function () { offset = 0; load(); };
    document.getElementById("d2-symbol").onchange = onFilt; document.getElementById("d2-action").onchange = onFilt; document.getElementById("d2-source").onchange = onFilt; document.getElementById("d2-refresh").onclick = load;
    var sp = (typeof URLSearchParams === "function") ? new URLSearchParams(location.search || "") : null;
    var qSym = sp ? String(sp.get("symbol") || "").trim().toUpperCase() : "", qKey = sp ? sp.get("key") : null;
    await load();
    if (qSym && qKey) {
      await showDecision(qSym, qKey);
      var det = document.getElementById("d2-detail");
      if (det) try { det.scrollIntoView({behavior: "smooth", block: "start"}); } catch (e) { /* ignore */ }
    }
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
      var attr = r.attribution || {};
      var mfeMae = (r.mfe_r == null && r.mae_r == null) ? "—" : (rowNum(r.mfe_r) + "R / " + rowNum(r.mae_r) + "R");
      var capTxt = r.capture_ratio == null ? "—" : (Number(r.capture_ratio) * 100).toFixed(1) + "%";
      var slipTxt = r.entry_slippage_r == null ? "—" : rowNum(r.entry_slippage_r) + "R";
      var trigTxt = (attr.gate_triggers && attr.gate_triggers.length) ? attr.gate_triggers.join(", ") : "—";
      var k = [
        ["Outcome", outcomeBadge(r.exit_reason) + (r.partial_done ? ' ' + badge("One-Shot", "teal") : ""), true],
        ["Net R", r.filled === false ? "— (no fill)" : rowNum(r.pnl_r)],
        ["Gross R / Fee R", r.filled === false ? "—" : (rowNum(r.gross_r) + " / " + fmt(r.fee_r, 3))],
        ["Net PnL / Fee ($)", (r.net_usdt == null ? "—" : "$" + fmt(r.net_usdt, 2)) + (r.fee_total == null ? "" : " (fee $" + fmt(r.fee_total, 2) + ")")],
        ["MFE / MAE (R)", mfeMae],
        ["Profit Capture", capTxt],
        ["Entry Slippage", slipTxt],
        ["Config Gen", r.config_fingerprint || "—"],
        ["Symbol", r.symbol],
        ["Order Type", (r.order_type || "—").toUpperCase()],
        ["Model / Release", (r.strategy || "—") + " · " + (r.release || "—")],
        ["Transport / Mode", trLbl],
        ["Side", r.side || "—"],
        ["Entry → Exit (VWAP)", r.filled === false ? ("LIMIT " + fmt(r.entry_ref, 2) + " (unfilled)") : (fmt(r.entry, 2) + " → " + fmt(r.exit, 2))],
        ["Orig SL / TP", fmt(r.sl, 2) + " / " + fmt(r.tp, 2)],
        ["Bars held / Wait", (r.bars_held == null ? "—" : r.bars_held) + " / " + (r.fill_wait_bars == null ? "—" : r.fill_wait_bars + " bars")],
        ["Gate / Regime", trigTxt + (attr.regime && attr.regime !== "unknown" ? " · " + attr.regime : "")],
        ["Decision TS", fmtTs(r.ts)],
        ["Exit TS", fmtTs(r.exit_ts)],
        ["Hard Guard", r.hard_guard_allowed == null ? "—" : (r.hard_guard_allowed ? "PASS" : "BLOCKED")]
      ];
      var srcKey = r.source_key || r.decision_ref || "";
      var decLinkHtml = (r.symbol && srcKey)
        ? '<div class="small muted" style="margin-top:10px"><a href="/decisions?symbol=' + encodeURIComponent(r.symbol) + '&key=' + encodeURIComponent(srcKey) + '">Inspect LLM Decision (rationale &amp; proposal) →</a></div>'
        : '';
      return oneShotTimeline(r) +
        '<div class="grid grid-4">' + k.map(function (x) { return '<div class="stat"><span class="label">' + esc(x[0]) + '</span><span class="value" style="font-size:13px">' + (x[2] === true ? x[1] : esc(x[1])) + '</span></div>'; }).join("") + '</div>' +
        '<div class="notice" style="margin-top:14px">' + (r.actual ? (r.filled === false ? 'Actual execution audit · LIMIT order cancelled unfilled (<code>no_fill</code> · reason: <code>' + esc(r.cancel_reason || 'cancelled') + '</code>) · mode ' + esc(r.mode || '—') + ' · execution_ref ' + esc(r.execution_ref || '—') + '; excluded from PnL/win-rate denominators.' : 'Actual execution audit · basis <code>executed_order</code> · mode ' + esc(r.mode || '—') + ' · execution_ref ' + esc(r.execution_ref || '—') + '.') : (r.filled === false ? 'Counterfactual audit · LIMIT order expired unfilled (<code>no_fill</code>) after valid_for_hours; excluded from PnL/win-rate denominators.' : 'Counterfactual audit · basis <code>' + esc(r.basis || 'llm_counterfactual') + '</code> · simulated on closed 15m bars with active One-Shot ExitPolicy.')) + '</div>' +
        decLinkHtml +
        '<details class="fold" style="margin-top:10px"><summary>Debug / keys</summary><pre class="raw">' + esc(JSON.stringify({key: r.key, source_key: r.source_key, source_stage: r.source_stage, cancel_reason: r.cancel_reason, config_fingerprint: r.config_fingerprint, attribution: r.attribution, partial_exit: r.partial_exit, transport: r.transport, deadline_ms: r.deadline_ms}, null, 2)) + '</pre></details>';
    }
    var audReqId = 0;
    async function load() {
      var myId = ++audReqId;
      var sym = document.getElementById("a2-symbol").value; var out = document.getElementById("a2-outcome").value;
      var raw = document.getElementById("a2-basis").value;
      var bas = raw.indexOf("actual") === 0 ? "actual" : raw;
      var mode = raw === "actual_live" ? "live" : raw === "actual_paper" ? "paper" : "";
      var q = "?basis=" + encodeURIComponent(bas) + (mode ? "&mode=" + mode : "") + (sym ? "&symbol=" + encodeURIComponent(sym) : "") + (out ? "&outcome=" + encodeURIComponent(out) : "");
      try {
        var d = await api("/api/audits" + q);
        if (myId !== audReqId) return;
        last = d.rows || [];
        var bEl = document.getElementById("v2-banner");
        if (bEl) bEl.innerHTML = "";
        var sel = document.getElementById("a2-symbol");
        var existing = {};
        Array.prototype.forEach.call(sel.options, function (o) { existing[o.value] = 1; });
        (d.symbols || []).forEach(function (s) {
          if (!existing[s]) {
            var o = document.createElement("option"); o.value = s; o.textContent = s; sel.appendChild(o);
            existing[s] = 1;
          }
        });
        document.getElementById("a2-body").innerHTML = auditRows(last);
        document.querySelectorAll("#a2-body tr[data-audit]").forEach(function (tr) {
          tr.onclick = function () {
            document.querySelectorAll("#a2-body tr.is-selected").forEach(function (x) { if (x.classList) x.classList.remove("is-selected"); });
            if (tr.classList) tr.classList.add("is-selected");
            var r = last.filter(function (x) { return x.key === tr.getAttribute("data-audit"); })[0];
            if (r) {
              var det = document.getElementById("a2-detail");
              det.innerHTML = renderAuditDetail(r);
              if (det.scrollIntoView) { try { det.scrollIntoView({behavior: "smooth", block: "nearest"}); } catch (e) { /* ignore */ } }
            }
          };
        });
      } catch (e) {
        banner("v2-banner", "Load failed: " + (e && e.message ? e.message : String(e)), "warn");
      }
    }
    document.getElementById("a2-symbol").onchange = load; document.getElementById("a2-outcome").onchange = load; document.getElementById("a2-basis").onchange = load; document.getElementById("a2-refresh").onclick = load;
    document.getElementById("a2-run").onclick = async function () {
      var btn = document.getElementById("a2-run");
      if (btn) btn.disabled = true;
      var sym = document.getElementById("a2-symbol").value;
      var note = document.getElementById("a2-note"); note.textContent = "running LLM audit" + (sym ? " (" + sym + ")" : " (all symbols)") + "…";
      try {
        var url = "/api/audits/run" + (sym ? "?symbol=" + encodeURIComponent(sym) : "");
        var r = await api(url, {method: "POST"});
        note.textContent = "LLM audit " + (sym || "ALL") + ": decisions=" + (r.decisions || 0) + " resolved=" + (r.resolved || 0) + " written=" + (r.written || 0) + " open=" + (r.open || 0) + " pending=" + (r.pending || 0);
        await load();
      } catch (e) { note.textContent = "audit failed: " + e.message; }
      finally { if (btn) btn.disabled = false; }
    };
    var sp = (typeof URLSearchParams === "function") ? new URLSearchParams(location.search || "") : null;
    var qSym = sp ? String(sp.get("symbol") || "").trim().toUpperCase() : "", qKey = sp ? sp.get("key") : null;
    if (qSym) {
      var sel0 = document.getElementById("a2-symbol");
      if (sel0) {
        var opt0 = document.createElement("option");
        opt0.value = qSym; opt0.textContent = qSym; opt0.selected = true;
        sel0.appendChild(opt0);
      }
    }
    await load();
    if (qKey && last.length) {
      var hit = last.filter(function (x) { return x.key === qKey || x.source_key === qKey || x.decision_ref === qKey; })[0];
      if (hit) {
        var det = document.getElementById("a2-detail");
        if (det) {
          det.innerHTML = renderAuditDetail(hit);
          try { det.scrollIntoView({behavior: "smooth", block: "start"}); } catch (e) { /* ignore */ }
        }
      }
    }
  }


  window.BSDashPages = window.BSDashPages || {};
  window.BSDashPages.decisions = initDecisions;
  window.BSDashPages.audits = initAudits;
})();
