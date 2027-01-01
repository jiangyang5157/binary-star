/* Dashboard v2 page controllers: Decisions, Audits. (Overview lives in dash_overview.js.) */
(function () {
  "use strict";
  var C = window.BSDash || {};
  var esc = C.esc, fmtTs = C.fmtTs, fmt = C.fmt, fmtUsd = C.fmtUsd || function (v) { return v == null ? "—" : (Number(v) < 0 ? "-$" : "$") + Math.abs(Number(v)).toFixed(2); },
      rowNum = C.rowNum, badge = C.badge, sideBadge = C.sideBadge, actionBadge = C.actionBadge,
      sourceBadge = C.sourceBadge, outcomeBadge = C.outcomeBadge, actualBadge = C.actualBadge,
      api = C.api, banner = C.banner, decisionRows = C.decisionRows,
      auditRows = C.auditRows, humanizeCode = C.humanizeCode, strategyChecks = C.strategyChecks;

  function syncUrlParams(params) {
    try {
      if (typeof URLSearchParams !== "function" || !window.history || !history.replaceState) return;
      var sp = new URLSearchParams();
      Object.keys(params).forEach(function (k) {
        if (params[k] !== "" && params[k] != null) sp.set(k, String(params[k]));
      });
      var qs = sp.toString();
      history.replaceState(null, "", location.pathname + (qs ? "?" + qs : ""));
    } catch (e) { /* ignore in tests */ }
  }

  function llmDecisionDetail(d) {
    var ll = d.llm || {}, s = ll.sizing || {}, v = ll.validation || {};
    var hg = d.hard_guard || ll.hard_guard || {};
    var lg = ll.light_gate || null;
    var sub = ll.submission, f = ll.facts || {};
    var src = String(ll.source_action || d.source_action || d.action || "").toUpperCase();
    var isErr = d.action === "error" || src === "ERROR" || src === "INVALID";
    var isMarket = src === "MARKET";
    var isOrder = !isErr && (src === "LIMIT" || isMarket);
    var oi = (d.selected && d.selected.order_intent) || {};
    var m = ll.model || {};
    var modelTxt = (m.id || d.strategy || "—") + (m.fallback_used ? (" (fallback from " + (m.primary_id || "primary") + ")") : "");
    var usage = ll.usage || {};
    var tokTotal = usage.total_tokens != null ? usage.total_tokens : ((usage.prompt_tokens || 0) + (usage.completion_tokens || 0) || null);
    var latTxt = ll.runtime_ms != null ? ((Number(ll.runtime_ms) / 1000).toFixed(1) + "s") : "—";
    var latTok = latTxt + (tokTotal != null ? (" · " + tokTotal + " tok") : "");
    var sizingTxt = s && s.applicable
      ? ((s.feasible ? "" : "INFEASIBLE · ") + (s.qty != null ? "qty " + fmt(s.qty, 4) : "—") + (s.notional_usdt != null ? " · $" + fmt(s.notional_usdt, 0) : ""))
      : "—";
    var lgTxt = lg
      ? ((lg.triggered === false ? "blocked: " + (lg.blocked_reason || "filtered") : ((lg.reasons || []).map(humanizeCode).join(", ") || "triggered")))
      : "—";
    var k = [
      ["Status", ll.status || "—"],
      ["Model / Prompt", (ll.is_chat_manual ? "chat manual" : modelTxt) + (ll.prompt_id ? " · " + ll.prompt_id : "")],
      ["Latency / Tokens", latTok],
      ["Confidence", ll.decision && ll.decision.confidence != null ? fmt(ll.decision.confidence, 2) : "—"],
      ["Reference", fmt(ll.reference_price, 2)],
      ["Account Cap / Risk", ll.account_sizing ? ("$" + fmt(ll.account_sizing.cap_usdt != null ? ll.account_sizing.cap_usdt : ll.account_sizing.cap, 0) + " · " + fmt(ll.account_sizing.risk_pct, 2) + "%") : "—"],
      ["Sizing / RR Net", (s && s.applicable ? sizingTxt : "—") + (f.applicable && f.rr_net != null ? (" · RR " + fmt(f.rr_net, 2)) : "")],
      ["Hard Guard / Gate", (hg.allowed === true ? "PASS" : (hg.allowed === false ? "BLOCKED" : "—")) + (lg ? " · " + lgTxt : "")]
    ];
    var html = '<div class="row wrap" style="margin-bottom:10px">' + badge(d.symbol, "neutral") +
      badge(src, isErr ? "bear" : (isOrder ? "gold" : "neutral")) + (isOrder ? sideBadge(d.side) : "") +
      sourceBadge(d.source_stage, d) +
      (m.fallback_used ? ' ' + badge("FALLBACK", "warn") : "") +
      (ll.decision && ll.decision.confidence != null
        ? ' <span class="badge neutral" title="LLM self-reported; record only, not used in sizing">confidence ' +
          esc(fmt(ll.decision.confidence, 2)) + "</span>" : "") + '</div>';
    html += '<div class="small muted" style="margin-bottom:10px">run <span class="mono">' + esc(ll.run_id || "") +
      '</span> · ' + esc(fmtTs(d.ts)) + ' · ' +
      esc(ll.is_chat_manual ? "chat manual · model unknown" : modelTxt) + '</div>';
    if (m.fallback_used && m.primary_error) {
      html += '<div class="notice warn" style="margin-bottom:10px"><b>Primary model failed → Fallback used</b> · ' + esc(m.primary_error) + '</div>';
    }
    if (isErr && ll.error) {
      html += '<div class="notice bad" style="margin-bottom:10px"><b>LLM run error</b> · ' + esc(ll.error) + '</div>';
    }
    html += '<div class="grid grid-4" style="margin-bottom:12px">' + k.map(function (x) {
      return '<div class="stat"><span class="label">' + esc(x[0]) + '</span><span class="value" style="font-size:13px">' + esc(x[1]) + '</span></div>';
    }).join("") + '</div>';
    if (isOrder) {
      var orderFields = isMarket
        ? [["Entry (ref)", fmt(oi.entry != null ? oi.entry : ll.reference_price, 2)],
           ["Stop loss", fmt(oi.stop_loss, 2)],
           ["Take profit", fmt(oi.take_profit, 2)],
           ["Order type", "MARKET"]]
        : [["Limit", fmt(oi.limit_price != null ? oi.limit_price : oi.entry, 2)],
           ["Stop loss", fmt(oi.stop_loss, 2)],
           ["Take profit", fmt(oi.take_profit, 2)],
           ["Valid for", (ll.valid_for_hours == null ? "—" : ll.valid_for_hours + "h") + (ll.valid_until_ms ? " (until " + fmtTs(ll.valid_until_ms) + ")" : "")]];
      html += '<div class="section-head"><h2>LLM order</h2><span class="hint">raw proposal · validation is advisory</span></div><div class="grid grid-4">' +
        orderFields.map(function (x) { return '<div class="stat"><span class="label">' + esc(x[0]) + '</span><span class="value" style="font-size:13px">' + esc(x[1]) + '</span></div>'; }).join("") + '</div>';
    } else if (!isErr) {
      html += '<div class="notice">HOLD — no LLM order.</div>';
    }
    if (ll.rationale) html += '<div class="section-head"><h2>LLM rationale</h2></div><div style="line-height:1.6">' + esc(ll.rationale) + '</div>';
    if (v.valid === false && (v.errors || []).length) {
      html += '<div class="notice warn" style="margin-top:12px"><b>Python validation 提醒（不阻断）</b><ul><li>' +
        v.errors.map(esc).join("</li><li>") + '</li></ul></div>';
    } else if (v.valid === true) {
      html += '<div class="notice ok" style="margin-top:12px">Python validation 通过</div>';
    }
    if (hg && hg.allowed === false && (hg.blocks || []).length) {
      html += '<div class="notice warn" style="margin-top:8px"><b>Hard Guard 拦截（强制 HOLD）</b><ul><li>' +
        hg.blocks.map(esc).join("</li><li>") + '</li></ul></div>';
    } else if (hg && hg.allowed === true && isOrder) {
      html += '<div class="notice ok" style="margin-top:8px">Hard Guard 通过' +
        (f.rr_net != null ? ' · rr_net ' + esc(fmt(f.rr_net, 2)) : '') +
        (f.fee_r_estimate != null ? ' · fee_r ' + esc(fmt(f.fee_r_estimate, 3)) + 'R' : '') + '</div>';
    }
    if (sub) {
      var subStatus = sub.status === "pending" ? "LIVE LIMIT 已挂单" : (sub.status === "filled" ? "LIVE 已成交" : sub.status);
      html += '<div class="notice" style="margin-top:12px">Live submission: <b>' + esc(subStatus) + '</b>' +
        (sub.order_id ? ' · order ' + esc(sub.order_id) : '') + (sub.error ? ' · ' + esc(sub.error) : '') + '</div>';
    }
    var a = d.audit, cf = d.counterfactual_audit;
    var audHtml = '<div class="empty">No resolved outcome audit for this decision yet.</div>';
    if (a) {
      var isUnfilled = a.filled === false || String(a.exit_reason || "").toLowerCase() === "no_fill";
      var tone = (a.exit_reason === "tp" || a.exit_reason === "be") ? "" : "warn";
      audHtml = '<div class="notice ' + tone + '">' + actualBadge(a) + ' ' + outcomeBadge(a.exit_reason) +
        (isUnfilled ? (a.cancel_reason ? ' · <code>' + esc(a.cancel_reason) + '</code>' : '') : ' <span class="mono">' + rowNum(a.pnl_r) + 'R</span>') +
        (a.net_usdt != null && !isUnfilled ? ' · <span class="mono">' + esc(fmtUsd(a.net_usdt, true)) + '</span>' : '') +
        ' · ' + esc(a.basis || "") + '</div>';
      if (cf && a.actual) {
        var cfUnf = cf.filled === false || String(cf.exit_reason || "").toLowerCase() === "no_fill";
        audHtml += '<div class="small muted" style="margin-top:6px">Counterfactual (SIM): ' + outcomeBadge(cf.exit_reason) +
          (cfUnf ? '' : ' <span class="mono">' + rowNum(cf.pnl_r) + 'R</span>') +
          ' · <a href="/audits?symbol=' + encodeURIComponent(d.symbol || "") + '&basis=llm&key=' + encodeURIComponent(d.key || "") + '">Inspect SIM →</a></div>';
      }
    }
    html += '<div class="section-head"><h2>Outcome audit</h2></div>' + audHtml;
    html += '<details class="fold" style="margin-top:12px"><summary>Raw LLM decision / provenance</summary><pre class="raw">' +
      esc(JSON.stringify({run_id: ll.run_id, source_action: src, status: ll.status, validation: v,
        sizing: s, facts: f, light_gate: lg, prompt_hash: ll.prompt_hash, input_hash: ll.input_hash,
        request_params: ll.request_params, usage: ll.usage}, null, 2)) + '</pre></details>';
    var links = [];
    if (isOrder && d.key) {
      var audBasis = a ? (a.actual ? (a.mode === "paper" ? "actual_paper" : "actual_live") : "llm") : "all";
      links.push('<a href="/audits?symbol=' + encodeURIComponent(d.symbol || "") + '&basis=' + encodeURIComponent(audBasis) + '&key=' + encodeURIComponent(d.key) + '">View in Audits →</a>');
    }
    if (ll.run_id) {
      links.push('<a href="/logs?symbol=' + encodeURIComponent(d.symbol || "") + '&window=10080&q=' + encodeURIComponent(ll.run_id) + '">View in Logs ↗</a>');
    }
    links.push('<a href="/tools#llm-strategy-run">Open LLM single-run</a>');
    html += '<div class="small muted row wrap" style="margin-top:10px;gap:14px">' + links.join("") + '</div>';
    return html;
  }

  async function initDecisions() {
    var offset = 0, limit = 100, total = 0, selectedKey = "";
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
      document.getElementById("d2-first").onclick = function () { offset = 0; load(true); };
      document.getElementById("d2-prev").onclick = function () { offset = Math.max(0, offset - limit); load(true); };
      document.getElementById("d2-next").onclick = function () { offset += limit; load(true); };
      document.getElementById("d2-last").onclick = function () { offset = Math.max(0, (pages - 1) * limit); load(true); };
      document.getElementById("d2-pagesize").onchange = function (e) { limit = Number(e.target.value || 100); offset = 0; load(true); };
    }
    function highlightSelected() {
      if (!selectedKey) return;
      document.querySelectorAll("#d2-body tr[data-dec]").forEach(function (tr) {
        var parts = String(tr.getAttribute("data-dec") || "").split("|");
        if (tr.classList) tr.classList.toggle("is-selected", parts[1] === selectedKey);
      });
    }
    var decReqId = 0;
    async function load(clearDetail) {
      var myId = ++decReqId;
      var sym = document.getElementById("d2-symbol").value;
      var act = document.getElementById("d2-action").value;
      var src = document.getElementById("d2-source").value;
      if (clearDetail) {
        selectedKey = "";
        var detBox = document.getElementById("d2-detail");
        if (detBox) detBox.innerHTML = '<div class="empty">Click a decision row.</div>';
      }
      syncUrlParams({symbol: sym, action: act === "" ? "all" : act, source: src, key: selectedKey});
      var q = "?limit=" + limit + "&offset=" + offset + (sym ? "&symbol=" + encodeURIComponent(sym) : "") + (act ? "&action=" + encodeURIComponent(act) : "") + (src ? "&source=" + encodeURIComponent(src) : "");
      try {
        var d = await api("/api/decisions" + q);
        if (myId !== decReqId) return;
        total = d.total;
        var bEl = document.getElementById("v2-banner");
        if (bEl) bEl.innerHTML = "";
        if (offset >= total && total > 0) { offset = Math.max(0, Math.floor((total - 1) / limit) * limit); return load(false); }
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
        var errN = Number(d.error_count || 0);
        var hasFilter = !!(sym || act || (src && src !== "all"));
        var globalMeta = c.enter != null
          ? (c.enter + " ENTER · " + c.hold + " HOLD" + (errN ? " · " + errN + " ERR" : ""))
          : "";
        document.getElementById("d2-count").textContent = hasFilter
          ? (d.total + " matched (global: " + (c.all != null ? c.all : d.total) + (globalMeta ? " · " + globalMeta : "") + ")")
          : ((globalMeta ? globalMeta + " · " : "") + d.total + " total");
        document.getElementById("d2-body").innerHTML = decisionRows(d.rows || [], true, true);
        renderPager((d.rows || []).length);
        document.querySelectorAll("#d2-body tr[data-dec]").forEach(function (tr) {
          tr.onclick = function () {
            document.querySelectorAll("#d2-body tr.is-selected").forEach(function (x) { if (x.classList) x.classList.remove("is-selected"); });
            if (tr.classList) tr.classList.add("is-selected");
            var a = tr.getAttribute("data-dec").split("|");
            selectedKey = a[1] || "";
            syncUrlParams({symbol: sym, action: act === "" ? "all" : act, source: src, key: selectedKey});
            Promise.resolve(showDecision(a[0], a[1])).then(function () {
              var det = document.getElementById("d2-detail");
              if (det && det.scrollIntoView) det.scrollIntoView({behavior: "smooth", block: "nearest"});
            });
          };
        });
        highlightSelected();
      } catch (e) {
        if (myId !== decReqId) return;
        banner("v2-banner", "Load failed: " + (e && e.message ? e.message : String(e)), "warn");
        var bodyEl = document.getElementById("d2-body");
        if (bodyEl && bodyEl.innerHTML.indexOf("Loading") >= 0) {
          bodyEl.innerHTML = '<tr><td colspan="7" class="muted" style="padding:20px;text-align:center">Failed to load decisions. Click Refresh to retry.</td></tr>';
        }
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
        html += '<details class="fold" style="margin-top:12px"><summary>Debug / keys (collapsed — for log correlation)</summary><pre class="raw">' + esc(JSON.stringify({symbol: sym, key: key, ts: d.ts, source_stage: d.source_stage, action: d.action, release: d.release, selected: sel, audit: audit ? {exit_reason: audit.exit_reason, pnl_r: audit.pnl_r, basis: audit.basis, counterfactual: audit.counterfactual} : null, source_payload: d.source_payload}, null, 2)) + '</pre></details>';
        box.innerHTML = html;
      } catch (e) { box.innerHTML = '<div class="notice warn">Load failed: ' + esc(e.message) + '</div>'; }
    }
    var onFilt = function () { offset = 0; return load(true); };
    document.getElementById("d2-symbol").onchange = onFilt;
    document.getElementById("d2-action").onchange = onFilt;
    document.getElementById("d2-source").onchange = onFilt;
    document.getElementById("d2-refresh").onclick = function () { return load(false); };
    var sp = (typeof URLSearchParams === "function") ? new URLSearchParams(location.search || "") : null;
    var qSym = sp ? String(sp.get("symbol") || "").trim().toUpperCase() : "";
    var qKey = sp ? (sp.get("key") || "") : "";
    var qAct = sp && sp.has("action") ? String(sp.get("action") || "") : null;
    var qSrc = sp && sp.has("source") ? String(sp.get("source") || "") : null;
    if (qSym) {
      var symSel0 = document.getElementById("d2-symbol");
      if (symSel0) {
        var opt0 = document.createElement("option"); opt0.value = qSym; opt0.textContent = qSym; opt0.selected = true;
        symSel0.appendChild(opt0);
      }
    }
    if (qAct !== null) {
      var actSel0 = document.getElementById("d2-action");
      if (actSel0) actSel0.value = (qAct === "all" ? "" : qAct);
    } else if (qKey) {
      var actSelK = document.getElementById("d2-action");
      if (actSelK) actSelK.value = "";
    }
    if (qSrc !== null) {
      var srcSel0 = document.getElementById("d2-source");
      if (srcSel0) srcSel0.value = qSrc;
    }
    selectedKey = qKey;
    await load(false);
    if (qKey) {
      if (!qSym) {
        document.querySelectorAll("#d2-body tr[data-dec]").forEach(function (tr) {
          var parts = String(tr.getAttribute("data-dec") || "").split("|");
          if (parts[1] === qKey && !qSym) qSym = parts[0] || "";
        });
      }
      if (qSym) {
        await showDecision(qSym, qKey);
        highlightSelected();
        var det = document.getElementById("d2-detail");
        if (det) try { det.scrollIntoView({behavior: "smooth", block: "start"}); } catch (e) { /* ignore */ }
      }
    }
  }

  async function initAudits() {
    var last = [], offset = 0, limit = 100, total = 0, selectedAuditKey = "", selectedAuditId = "";
    var activeProfile = {micro: "15m", macro: "1h", one_shot_trigger_r: 1.0};
    function auditRowId(r) { return (r && r.key ? r.key : "") + "|" + (r && r.mode ? r.mode : ""); }

    function oneShotTimeline(r) {
      var pe = r && r.partial_exit;
      if (!pe) return "";
      var trigR = Number(r.trigger_r || pe.trigger_r || activeProfile.one_shot_trigger_r || 1.0);
      var trigTxt = "+" + (isFinite(trigR) ? trigR.toFixed(1) : "1.0") + "R";
      var isSplit = pe.split_executed !== false && pe.price != null && Number(pe.price) > 0;
      var partQtyTxt = !isSplit ? "BE armed" : (pe.qty ? (fmt(pe.qty, 4) + " qty") : (pe.partial_frac != null ? Math.round(Number(pe.partial_frac) * 100) + "%" : "partial"));
      var remQtyTxt = !isSplit ? "100% pos" : (pe.remaining_qty ? (fmt(pe.remaining_qty, 4) + " rem") : (pe.partial_frac != null ? Math.round((1 - Number(pe.partial_frac)) * 100) + "% runner" : "runner"));
      var step2Val = isSplit
        ? ("@ " + fmt(pe.price, 2) + " · BE " + fmt(pe.new_sl, 2))
        : ("BE SL → " + fmt(pe.new_sl, 2));
      var runnerVal = pe.runner_exit_price != null
        ? (String(r.exit_reason || "").toUpperCase() + " @ " + fmt(pe.runner_exit_price, 2))
        : (String(r.exit_reason || "").toUpperCase() + " · VWAP " + fmt(r.exit, 2));
      return '<div class="oneshot-timeline">' +
        '<div class="os-step"><span class="os-lbl">1 · Entry (' + esc((r.order_type || "order").toUpperCase()) + ')</span><span class="os-val mono">' + esc(r.side || "") + ' @ ' + esc(fmt(r.entry, 2)) + '</span><span class="small muted">' + esc(fmtTs(r.ts)) + '</span></div>' +
        '<span class="os-arrow">→</span>' +
        '<div class="os-step"><span class="os-lbl">2 · One-Shot ' + esc(trigTxt) + ' (' + esc(partQtyTxt) + ')</span><span class="os-val mono">' + esc(step2Val) + '</span><span class="small muted">' + (pe.ts ? esc(fmtTs(pe.ts)) : 'triggered') + '</span></div>' +
        '<span class="os-arrow">→</span>' +
        '<div class="os-step"><span class="os-lbl">3 · Runner Exit (' + esc(remQtyTxt) + ')</span><span class="os-val mono">' + esc(runnerVal) + '</span><span class="small muted">Blended ' + esc(fmt(r.exit, 2)) + ' · ' + esc(rowNum(r.pnl_r)) + 'R</span></div>' +
      '</div>';
    }
    function statGrid(items) {
      return '<div class="grid grid-4">' + items.map(function (x) {
        return '<div class="stat"><span class="label">' + esc(x[0]) + '</span><span class="value" style="font-size:13px">' + (x[2] === true ? x[1] : esc(x[1])) + '</span></div>';
      }).join("") + '</div>';
    }
    function renderAuditDetail(r) {
      var tr = r.transport || {};
      var trLbl = tr.kind ? (tr.kind + (tr.mode ? " / " + tr.mode : "")) : (r.mode || "—");
      var attr = r.attribution || {};
      var isUnfilled = r.filled === false || String(r.exit_reason || "").toLowerCase() === "no_fill";
      var mfeMae = (r.mfe_r == null && r.mae_r == null) ? "—" : (rowNum(r.mfe_r) + "R / " + rowNum(r.mae_r) + "R");
      var capTxt = r.capture_ratio == null ? "—" : (Number(r.capture_ratio) * 100).toFixed(1) + "%";
      var slipTxt = r.entry_slippage_r == null ? "—" : rowNum(r.entry_slippage_r) + "R";
      var trigTxt = (attr.gate_triggers && attr.gate_triggers.length) ? attr.gate_triggers.join(", ") : "—";
      var regClean = r.regime_label || attr.regime_label || (attr.regime && String(attr.regime).charAt(0) !== "{" && attr.regime !== "unknown" ? String(attr.regime) : "");
      var netUsdTxt = r.net_usdt == null ? "—" : fmtUsd(r.net_usdt, true);
      var feeTxt = r.fee_total == null ? "" : (" (fee " + fmtUsd(r.fee_total, false) + ")");

      var grpResult = [
        ["Outcome", outcomeBadge(r.exit_reason) + (r.partial_done ? ' ' + badge("One-Shot", "teal") : "") + ' ' + actualBadge(r), true],
        ["Net R", isUnfilled ? "— (no fill)" : rowNum(r.pnl_r)],
        ["Gross R / Fee R", isUnfilled ? "—" : (rowNum(r.gross_r) + " / " + fmt(r.fee_r, 3))],
        ["Net PnL / Fee ($)", netUsdTxt + feeTxt],
        ["MFE / MAE (R)", mfeMae],
        ["Profit Capture", capTxt],
        ["Entry Slippage", slipTxt],
        ["Bars held / Wait", (r.bars_held == null ? "—" : r.bars_held) + " / " + (r.fill_wait_bars == null ? "—" : r.fill_wait_bars + " bars")]
      ];
      var grpOrder = [
        ["Symbol / Side", (r.symbol || "—") + " · " + String(r.side || "—").toUpperCase()],
        ["Order Type", (r.order_type || "—").toUpperCase()],
        ["Entry → Exit (VWAP)", isUnfilled ? ("LIMIT " + fmt(r.entry_ref, 2) + " (unfilled)") : (fmt(r.entry, 2) + " → " + fmt(r.exit, 2))],
        ["Orig SL / TP", fmt(r.sl, 2) + " / " + fmt(r.tp, 2)],
        ["Decision TS", fmtTs(r.ts)],
        ["Exit TS", fmtTs(r.exit_ts)],
        ["Transport / Mode", trLbl],
        ["Model / Release", (r.strategy || "—") + " · " + (r.release || "—")]
      ];
      var grpAttr = [
        ["Gate / Regime", trigTxt + (regClean ? " · " + regClean : "")],
        ["Hard Guard", r.hard_guard_allowed == null ? "—" : (r.hard_guard_allowed ? "PASS" : "BLOCKED")],
        ["Config Gen", r.config_fingerprint || "—"],
        ["Execution Ref", r.execution_ref || "—"]
      ];
      var srcKey = r.source_key || r.decision_ref || "";
      var runId = srcKey.indexOf("llm_strategy_run:") === 0 ? srcKey.slice("llm_strategy_run:".length) : "";
      var links = [];
      if (r.symbol && srcKey) {
        links.push('<a href="/decisions?symbol=' + encodeURIComponent(r.symbol) + '&key=' + encodeURIComponent(srcKey) + '">Inspect LLM Decision →</a>');
        var altBasis = r.actual ? "llm" : "actual_all";
        var altLbl = r.actual ? "Compare Counterfactual (SIM) →" : "Compare Actual Execution →";
        links.push('<a href="/audits?symbol=' + encodeURIComponent(r.symbol) + '&basis=' + altBasis + '&key=' + encodeURIComponent(srcKey) + '">' + altLbl + '</a>');
      }
      if (r.symbol && (runId || r.execution_ref)) {
        links.push('<a href="/logs?symbol=' + encodeURIComponent(r.symbol) + '&window=10080&q=' + encodeURIComponent(r.execution_ref || runId) + '">View in Logs ↗</a>');
      }
      var microTf = activeProfile.micro || "15m";
      var noticeHtml = r.actual
        ? (isUnfilled
          ? 'Actual execution audit · LIMIT order cancelled unfilled (<code>no_fill</code> · reason: <code>' + esc(r.cancel_reason || 'cancelled') + '</code>) · mode ' + esc(r.mode || '—') + ' · execution_ref ' + esc(r.execution_ref || '—') + '; excluded from PnL/win-rate denominators.'
          : 'Actual execution audit · basis <code>executed_order</code> · mode ' + esc(r.mode || '—') + ' · execution_ref ' + esc(r.execution_ref || '—') + '.')
        : (isUnfilled
          ? 'Counterfactual audit · LIMIT order expired unfilled (<code>no_fill</code>) after valid_for_hours; excluded from PnL/win-rate denominators.'
          : 'Counterfactual audit · basis <code>' + esc(r.basis || 'llm_counterfactual') + '</code> · simulated on closed ' + esc(microTf) + ' bars with active One-Shot ExitPolicy.');
      return oneShotTimeline(r) +
        '<div class="detail-grp-head">Result &amp; PnL</div>' + statGrid(grpResult) +
        '<div class="detail-grp-head">Order &amp; Execution</div>' + statGrid(grpOrder) +
        '<div class="detail-grp-head">Context &amp; Attribution</div>' + statGrid(grpAttr) +
        '<div class="notice" style="margin-top:14px">' + noticeHtml + '</div>' +
        (links.length ? '<div class="small muted row wrap" style="margin-top:10px;gap:14px">' + links.join("") + '</div>' : '') +
        '<details class="fold" style="margin-top:10px"><summary>Debug / keys</summary><pre class="raw">' + esc(JSON.stringify({key: r.key, source_key: r.source_key, source_stage: r.source_stage, cancel_reason: r.cancel_reason, config_fingerprint: r.config_fingerprint, attribution: r.attribution, partial_exit: r.partial_exit, transport: r.transport, deadline_ms: r.deadline_ms}, null, 2)) + '</pre></details>';
    }
    function renderPager(rowsLen) {
      var pager = document.getElementById("a2-pager");
      if (!pager) return;
      var pages = Math.max(1, Math.ceil(total / limit));
      if (offset >= total && total > 0) offset = Math.max(0, Math.floor((total - 1) / limit) * limit);
      var from = total ? offset + 1 : 0, to = Math.min(total, offset + rowsLen);
      pager.innerHTML = '<button class="btn sm" id="a2-first"' + (offset <= 0 ? ' disabled' : '') + '>« First</button>' +
        '<button class="btn sm" id="a2-prev"' + (offset <= 0 ? ' disabled' : '') + '>← Prev</button>' +
        '<span class="small muted">' + (total ? from + '–' + to + ' / ' + total : '0 / 0') + ' · page ' + (Math.floor(offset / limit) + 1) + ' / ' + pages + '</span>' +
        '<button class="btn sm" id="a2-next"' + (offset + limit >= total ? ' disabled' : '') + '>Next →</button>' +
        '<button class="btn sm" id="a2-last"' + (offset + limit >= total ? ' disabled' : '') + '>Last »</button>' +
        '<span class="spacer"></span><label class="small muted" for="a2-pagesize">Per page</label>' +
        '<select class="input" id="a2-pagesize" aria-label="Rows per page"><option value="50"' + (limit === 50 ? ' selected' : '') + '>50</option><option value="100"' + (limit === 100 ? ' selected' : '') + '>100</option><option value="200"' + (limit === 200 ? ' selected' : '') + '>200</option></select>' +
        '<span class="small muted">latest first</span>';
      document.getElementById("a2-first").onclick = function () { offset = 0; load(true); };
      document.getElementById("a2-prev").onclick = function () { offset = Math.max(0, offset - limit); load(true); };
      document.getElementById("a2-next").onclick = function () { offset += limit; load(true); };
      document.getElementById("a2-last").onclick = function () { offset = Math.max(0, (pages - 1) * limit); load(true); };
      document.getElementById("a2-pagesize").onchange = function (e) { limit = Number(e.target.value || 100); offset = 0; load(true); };
    }
    var audReqId = 0;
    async function load(clearDetail) {
      var myId = ++audReqId;
      var sym = document.getElementById("a2-symbol").value;
      var out = document.getElementById("a2-outcome").value;
      var raw = document.getElementById("a2-basis").value;
      var bas = raw.indexOf("actual") === 0 ? "actual" : raw;
      var mode = raw === "actual_live" ? "live" : raw === "actual_paper" ? "paper" : "";
      if (clearDetail) {
        selectedAuditKey = "";
        selectedAuditId = "";
        var det0 = document.getElementById("a2-detail");
        if (det0) det0.innerHTML = '<div class="empty">Click an audit row to inspect full details.</div>';
      }
      syncUrlParams({symbol: sym, basis: raw === "all" ? "" : raw, outcome: out, key: selectedAuditKey});
      var q = "?basis=" + encodeURIComponent(bas) + "&limit=" + limit + "&offset=" + offset + (mode ? "&mode=" + mode : "") + (sym ? "&symbol=" + encodeURIComponent(sym) : "") + (out ? "&outcome=" + encodeURIComponent(out) : "");
      try {
        var d = await api("/api/audits" + q);
        if (myId !== audReqId) return;
        if (d.profile) activeProfile = Object.assign(activeProfile, d.profile);
        last = d.rows || [];
        total = d.total != null ? Number(d.total) : last.length;
        var bEl = document.getElementById("v2-banner");
        if (bEl) bEl.innerHTML = "";
        if (offset >= total && total > 0) { offset = Math.max(0, Math.floor((total - 1) / limit) * limit); return load(false); }
        var sel = document.getElementById("a2-symbol");
        var existing = {};
        Array.prototype.forEach.call(sel.options, function (o) { existing[o.value] = 1; });
        (d.symbols || []).forEach(function (s) {
          if (!existing[s]) {
            var o = document.createElement("option"); o.value = s; o.textContent = s; sel.appendChild(o);
            existing[s] = 1;
          }
        });
        var cntEl = document.getElementById("a2-count");
        if (cntEl) {
          var c = d.counts || {};
          var parts = [total + " total"];
          if (bas === "all" && (c.actual != null || c.llm != null)) parts.push((c.actual || 0) + " ACT · " + (c.llm || 0) + " SIM");
          if (c.limit_fill_rate != null) parts.push("fill " + Math.round(c.limit_fill_rate * 100) + "%");
          cntEl.textContent = parts.join(" · ");
        }
        document.getElementById("a2-body").innerHTML = auditRows(last);
        renderPager(last.length);
        document.querySelectorAll("#a2-body tr[data-audit]").forEach(function (tr) {
          var trId = (tr.getAttribute("data-audit") || "") + "|" + (tr.getAttribute("data-audit-mode") || "");
          if (selectedAuditId && trId === selectedAuditId && tr.classList) tr.classList.add("is-selected");
          tr.onclick = function () {
            document.querySelectorAll("#a2-body tr.is-selected").forEach(function (x) { if (x.classList) x.classList.remove("is-selected"); });
            if (tr.classList) tr.classList.add("is-selected");
            var idxAttr = tr.getAttribute("data-audit-idx");
            var r = (idxAttr != null && idxAttr !== "" && last[Number(idxAttr)]) ? last[Number(idxAttr)] : last.filter(function (x) { return x.key === tr.getAttribute("data-audit"); })[0];
            if (r) {
              selectedAuditKey = r.key || "";
              selectedAuditId = auditRowId(r);
              syncUrlParams({symbol: sym, basis: raw === "all" ? "" : raw, outcome: out, key: selectedAuditKey});
              var det = document.getElementById("a2-detail");
              det.innerHTML = renderAuditDetail(r);
              if (det.scrollIntoView) { try { det.scrollIntoView({behavior: "smooth", block: "nearest"}); } catch (e) { /* ignore */ } }
            }
          };
        });
      } catch (e) {
        if (myId !== audReqId) return;
        banner("v2-banner", "Load failed: " + (e && e.message ? e.message : String(e)), "warn");
        var bodyEl = document.getElementById("a2-body");
        if (bodyEl && bodyEl.innerHTML.indexOf("Loading") >= 0) {
          bodyEl.innerHTML = '<tr><td colspan="10" class="muted" style="padding:20px;text-align:center">Failed to load audits. Click Refresh to retry.</td></tr>';
        }
      }
    }
    var onAudFilt = function () { offset = 0; return load(true); };
    document.getElementById("a2-symbol").onchange = onAudFilt;
    document.getElementById("a2-outcome").onchange = onAudFilt;
    document.getElementById("a2-basis").onchange = onAudFilt;
    document.getElementById("a2-refresh").onclick = function () { return load(false); };
    document.getElementById("a2-run").onclick = async function () {
      var btn = document.getElementById("a2-run");
      if (btn) btn.disabled = true;
      var sym = document.getElementById("a2-symbol").value;
      var note = document.getElementById("a2-note"); note.textContent = "running LLM audit" + (sym ? " (" + sym + ")" : " (all symbols)") + "…";
      try {
        var url = "/api/audits/run" + (sym ? "?symbol=" + encodeURIComponent(sym) : "");
        var r = await api(url, {method: "POST"});
        note.textContent = "LLM audit " + (sym || "ALL") + ": decisions=" + (r.decisions || 0) +
          " resolved=" + (r.resolved || 0) + " written=" + (r.written || 0) +
          (r.reused ? " reused=" + r.reused : "") +
          (r.no_fill ? " no_fill=" + r.no_fill : "") +
          " open=" + (r.open || 0) + " pending=" + (r.pending || 0) +
          (r.failed ? " failed=" + r.failed : "");
        await load(false);
      } catch (e) { note.textContent = "audit failed: " + e.message; }
      finally { if (btn) btn.disabled = false; }
    };
    var sp = (typeof URLSearchParams === "function") ? new URLSearchParams(location.search || "") : null;
    var qSym = sp ? String(sp.get("symbol") || "").trim().toUpperCase() : "";
    var qKey = sp ? (sp.get("key") || "") : "";
    var qBas = sp ? String(sp.get("basis") || "") : "";
    var qOut = sp ? String(sp.get("outcome") || "") : "";
    if (qSym) {
      var sel0 = document.getElementById("a2-symbol");
      if (sel0) {
        var opt0 = document.createElement("option");
        opt0.value = qSym; opt0.textContent = qSym; opt0.selected = true;
        sel0.appendChild(opt0);
      }
    }
    if (qBas) {
      var basSel0 = document.getElementById("a2-basis");
      if (basSel0) basSel0.value = (qBas === "actual" ? "actual_all" : qBas);
    }
    if (qOut) {
      var outSel0 = document.getElementById("a2-outcome");
      if (outSel0) outSel0.value = qOut;
    }
    if (qKey) selectedAuditKey = qKey;
    await load(false);
    if (qKey) {
      var pool = last;
      var findHit = function (arr) {
        var ms = (arr || []).filter(function (x) { return x.key === qKey || x.source_key === qKey || x.decision_ref === qKey; });
        return (qBas.indexOf("actual") === 0 ? ms.filter(function (x) { return x.actual; })[0] : null) || ms[0];
      };
      var hit = findHit(pool);
      if (!hit && total > pool.length) {
        try {
          var rawB = document.getElementById("a2-basis").value;
          var basB = rawB.indexOf("actual") === 0 ? "actual" : rawB;
          var modeB = rawB === "actual_live" ? "live" : rawB === "actual_paper" ? "paper" : "";
          var symB = document.getElementById("a2-symbol").value;
          var outB = document.getElementById("a2-outcome").value;
          var fbUrl = "/api/audits?basis=" + encodeURIComponent(basB) + "&limit=1000&offset=0" +
            (modeB ? "&mode=" + modeB : "") + (symB ? "&symbol=" + encodeURIComponent(symB) : "") + (outB ? "&outcome=" + encodeURIComponent(outB) : "");
          var fbData = await api(fbUrl);
          hit = findHit((fbData && fbData.rows) || []);
        } catch (e) { /* ignore fallback error */ }
      }
      if (hit) {
        selectedAuditKey = hit.key || "";
        selectedAuditId = auditRowId(hit);
        syncUrlParams({symbol: qSym, basis: qBas === "all" ? "" : qBas, outcome: qOut, key: selectedAuditKey});
        document.querySelectorAll("#a2-body tr[data-audit]").forEach(function (tr) {
          var trId = (tr.getAttribute("data-audit") || "") + "|" + (tr.getAttribute("data-audit-mode") || "");
          if (tr.classList) tr.classList.toggle("is-selected", trId === selectedAuditId);
        });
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
