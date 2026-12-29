/* Dashboard v2 page controllers: Overview, Decisions, Audits. */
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

  async function initOverview() {
    var inFlight = false, hydrated = false;
    function withTimeout(promise, ms) {
      return new Promise(function (resolve, reject) {
        var settled = false;
        var t = setTimeout(function () {
          if (!settled) { settled = true; reject(new Error("Request timed out (" + Math.round(ms / 1000) + "s)")); }
        }, ms);
        promise.then(function (v) {
          if (!settled) { settled = true; clearTimeout(t); resolve(v); }
        }, function (err) {
          if (!settled) { settled = true; clearTimeout(t); reject(err); }
        });
      });
    }
    async function load() {
      if (inFlight) return;
      inFlight = true;
      try {
        var settled = await Promise.allSettled([
          withTimeout(api("/api/live"), 12000),
          withTimeout(api("/api/overview"), 12000),
          withTimeout(api("/api/performance?basis=actual"), 12000),
          withTimeout(api("/api/performance?basis=llm"), 12000)
        ]);
        var liveOk = settled[0].status === "fulfilled";
        var ovOk = settled[1].status === "fulfilled";
        if (!liveOk && !ovOk) {
          throw (settled[0].reason || settled[1].reason || new Error("Overview API unavailable"));
        }
        var live = liveOk ? settled[0].value : {};
        var data = ovOk ? settled[1].value : {};
        var perfA = settled[2].status === "fulfilled" ? settled[2].value : {};
        var perfL = settled[3].status === "fulfilled" ? settled[3].value : {};
        var failed = settled.filter(function (x) { return x.status === "rejected"; });

        if (failed.length) {
          banner("v2-banner", "Some overview panels failed to load (" + failed.length + "/4) — showing partial data.", "warn");
        } else if (liveOk && !live.available) {
          banner("v2-banner", "Binance credentials not configured — Paper Live mode only.", "warn");
        } else {
          document.getElementById("v2-banner").innerHTML = "";
        }

        var sessions = live.sessions || {};
        var allSyms = data.symbols || Object.keys(sessions) || [];
        var presetSyms = (live.presets && live.presets.symbols) || {};
        var syms = allSyms.filter(function (s) {
          var x = sessions[s] || {};
          if (x.running || x.stopping || x.pending || x.position) return true;
          return !presetSyms[s] || presetSyms[s].enabled !== false;
        });
        var a = live.account || {};
        var liveN = Number(a.live_running || 0);
        var paperN = Number(a.paper_running || 0);
        var runN = Number(a.running || 0);
        var openN = Number(a.open_positions || 0);
        var pendingN = syms.filter(function (s) {
          var x = sessions[s];
          return !!(x && (x.pending || x.pending_order));
        }).length;
        var isPaperOnly = paperN > 0 && liveN === 0;
        var eqMain = isPaperOnly
          ? (a.paper_equity_usdt == null ? "—" : "$" + fmt(a.paper_equity_usdt, 2))
          : (a.live_equity_usdt == null ? "—" : "$" + fmt(a.live_equity_usdt, 2));
        var eqSub = runN > 0
          ? (liveN > 0 ? liveN + "/" + syms.length + " Live" : paperN + "/" + syms.length + " Paper")
          : "All engines stopped";
        var actR = perfA.net_r == null ? null : Number(perfA.net_r);
        var actTone = actR == null ? "" : (actR >= 0 ? " ok" : " bad");
        var actSub = (perfA.n || 0) + " closed" + (perfA.pf != null ? " · PF " + fmt(perfA.pf, 2) : "") + (perfA.worst_r != null ? " · Min " + rowNum(perfA.worst_r) + "R" : "");
        var llmR = perfL.net_r == null ? null : Number(perfL.net_r);
        var llmTone = llmR == null ? "" : (llmR >= 0 ? " ok" : " bad");
        var llmSub = (perfL.n || 0) + " audited" + (perfL.pf != null ? " · PF " + fmt(perfL.pf, 2) : "");
        var pendSubHtml = pendingN > 0
          ? '<span class="acc-sub warn">' + esc(pendingN + " pending" + (a.pending_risk_usdt ? " · $" + fmt(a.pending_risk_usdt, 2) + " risk" : "")) + '</span>'
          : '<span class="acc-sub">0 pending</span>';

        document.getElementById("ov-hero").innerHTML = '<div class="live-account-grid">' +
          '<a class="stat acc-hero ov-kpi-link" href="/live"><span class="label">' + esc(isPaperOnly ? "Paper Equity" : "Live Equity") + '</span><span class="value mono acc-val-lg">' + esc(eqMain) + '</span><span class="acc-sub"><span class="acc-dot' + (runN > 0 ? ' on' : '') + '" style="display:inline-block;margin-right:5px;vertical-align:middle"></span>' + esc(eqSub) + '</span></a>' +
          '<a class="stat ov-kpi-link" href="/live"><span class="label">Active Orders</span><span class="value mono acc-val">' + esc(openN + " open") + '</span>' + pendSubHtml + '</a>' +
          '<a class="stat ov-kpi-link" href="/performance"><span class="label">Actual Net R</span><span class="value mono acc-val' + actTone + '">' + esc(actR == null ? "—" : rowNum(actR) + "R") + '</span><span class="acc-sub">' + esc(actSub) + '</span></a>' +
          '<a class="stat ov-kpi-link" href="/performance"><span class="label">LLM Audit Net R</span><span class="value mono acc-val' + llmTone + '">' + esc(llmR == null ? "—" : rowNum(llmR) + "R") + '</span><span class="acc-sub">' + esc(llmSub) + '</span></a>' +
        '</div>';

        var perSym = data.per_symbol || {};
        document.getElementById("ov-symbols").innerHTML = syms.map(function (sym) {
          var s = sessions[sym] || {};
          var ps = perSym[sym] || {};
          var isRun = !!(s.running || s.stopping);
          var modeLbl = isRun ? (s.mode === "paper" ? "PAPER" : "LIVE") : "OFF";
          var pos = s.position;
          var pend = s.pending_order;
          var mark = Number((pos && pos.mark_price) || s.mark_price || 0);
          var stateHtml = '<span class="badge neutral">FLAT</span>';
          var detailTxt = "";
          if (pos && Number(pos.entry) > 0) {
            var side = String(pos.side || "").toUpperCase();
            var origSl = Number(pos.orig_sl || pos.stop_loss || 0);
            var risk = origSl > 0 ? Math.abs(Number(pos.entry) - origSl) : 0;
            var rStr = "";
            if (mark > 0 && risk > 1e-12) {
              var rv = (side === "LONG" ? (mark - Number(pos.entry)) : (Number(pos.entry) - mark)) / risk;
              rStr = ' <span class="mono ' + (rv >= 0 ? 'ok' : 'bad') + '">' + (rv >= 0 ? "+" : "") + rv.toFixed(2) + 'R</span>';
            }
            stateHtml = badge(side + " OPEN", side === "LONG" ? "bull" : "bear") + rStr;
            detailTxt = "Entry " + fmt(pos.entry, 2) + (mark > 0 ? " · Mark " + fmt(mark, 2) : "");
          } else if (pend) {
            var pSide = String(pend.side || "").toUpperCase();
            var lim = Number(pend.limit_price != null ? pend.limit_price : pend.entry_ref || 0);
            var dStr = (mark > 0 && lim > 0) ? (" Δ " + (((lim - mark) / mark) * 100 >= 0 ? "+" : "") + (((lim - mark) / mark) * 100).toFixed(2) + "%") : "";
            stateHtml = badge(pSide + " LIMIT", "warn");
            detailTxt = "@ " + fmt(lim, 2) + dStr;
          } else {
            var tr = s.pipeline_trace || {};
            if (tr.in_flight) detailTxt = "Cycle running…";
            else if (tr.gate && !tr.gate.triggered && tr.gate.blocked_reason) detailTxt = "Gate: " + humanizeCode(tr.gate.blocked_reason);
            else if (tr.llm && tr.llm.raw_action) detailTxt = "Last LLM: " + String(tr.llm.raw_action).toUpperCase();
            else detailTxt = isRun ? "Monitoring 1h bar" : "Loop stopped";
          }
          var la = ps.latest_actual;
          var lastTxt = la
            ? ("Last: " + String(la.exit_reason || "").toUpperCase() + " " + (la.pnl_r != null ? rowNum(la.pnl_r) + "R" : ""))
            : "No actual trades yet";
          return '<a class="card ov-sym-card" href="/live">' +
            '<div class="ov-sym-head"><span class="mono ov-sym-name">' + esc(sym) + '</span><span class="ov-sym-mode' + (isRun ? ' on' : '') + '"><span class="acc-dot' + (isRun ? ' on' : '') + '"></span>' + esc(modeLbl) + '</span></div>' +
            '<div class="ov-sym-state">' + stateHtml + '</div>' +
            '<div class="ov-sym-detail mono">' + esc(detailTxt) + '</div>' +
            '<div class="ov-sym-foot">' + esc(lastTxt) + '</div>' +
          '</a>';
        }).join("") || '<div class="card"><div class="empty">No symbols configured.</div></div>';
        hydrated = true;
      } catch (e) {
        banner("v2-banner", "Load failed: " + (e && e.message ? e.message : String(e)), "warn");
        if (!hydrated) {
          document.getElementById("ov-hero").innerHTML = '<div class="empty">Failed to load overview. <button class="btn sm" id="ov-retry" style="margin-left:8px">Retry</button></div>';
          document.getElementById("ov-symbols").innerHTML = "";
          var btn = document.getElementById("ov-retry");
          if (btn) btn.onclick = load;
        }
      } finally {
        inFlight = false;
      }
    }
    document.addEventListener("visibilitychange", function () {
      if (!document.hidden) load();
    });
    await load();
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
      return oneShotTimeline(r) +
        '<div class="grid grid-4">' + k.map(function (x) { return '<div class="stat"><span class="label">' + esc(x[0]) + '</span><span class="value" style="font-size:13px">' + (x[2] === true ? x[1] : esc(x[1])) + '</span></div>'; }).join("") + '</div>' +
        '<div class="notice" style="margin-top:14px">' + (r.actual ? (r.filled === false ? 'Actual execution audit · LIMIT order cancelled unfilled (<code>no_fill</code> · reason: <code>' + esc(r.cancel_reason || 'cancelled') + '</code>) · mode ' + esc(r.mode || '—') + ' · execution_ref ' + esc(r.execution_ref || '—') + '; excluded from PnL/win-rate denominators.' : 'Actual execution audit · basis <code>executed_order</code> · mode ' + esc(r.mode || '—') + ' · execution_ref ' + esc(r.execution_ref || '—') + '.') : (r.filled === false ? 'Counterfactual audit · LIMIT order expired unfilled (<code>no_fill</code>) after valid_for_hours; excluded from PnL/win-rate denominators.' : 'Counterfactual audit · basis <code>' + esc(r.basis || 'llm_counterfactual') + '</code> · simulated on closed 15m bars with active One-Shot ExitPolicy.')) + '</div>' +
        '<details class="fold" style="margin-top:10px"><summary>Debug / keys</summary><pre class="raw">' + esc(JSON.stringify({key: r.key, source_key: r.source_key, source_stage: r.source_stage, cancel_reason: r.cancel_reason, config_fingerprint: r.config_fingerprint, attribution: r.attribution, partial_exit: r.partial_exit, transport: r.transport, deadline_ms: r.deadline_ms}, null, 2)) + '</pre></details>';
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
