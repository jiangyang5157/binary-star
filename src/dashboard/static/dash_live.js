/* Dashboard v2 page controller: Live & Paper Live sessions. */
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

  async function initLive() {
    var liveAvailable = false, state = {}, dirty = {}, configDrawerOpen = {}, presetsHydrated = false, presetsDoc = null, symbolList = [], accountData = {}, previewCache = {}, livePollInFlight = false;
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
    function getState(sym) { if (!state[sym]) state[sym] = {risk: "1", cap: "", equity: "1000", strategy: "llm", enabled: true}; return state[sym]; }
    function isSymbolEnabled(sym, session) {
      var x = session || (window.__liveSessions || {})[sym] || {};
      if (x.running || x.stopping || x.pending || x.position) return true;
      return getState(sym).enabled !== false;
    }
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
    function stratPipeHtml(s) {
      var running = !!(s && (s.running || s.stopping));
      var t = (s && s.pipeline_trace) || {};
      var state = String(t.state || "idle");
      var inFlight = !!t.in_flight;
      var pos = s && s.position;
      var pend = s && s.pending_order;
      var os = (s && s.one_shot) || {};
      var g = t.gate || null;
      var llm = t.llm || null;
      var guard = t.guard || null;
      var skip = String(t.skip_reason || "");

      var nodes = [
        {id: "bar", label: "1h Bar", st: "idle", sub: ""},
        {id: "gate", label: "Light Gate", st: "idle", sub: ""},
        {id: "timesfm", label: "TimesFM", st: "idle", sub: ""},
        {id: "llm", label: "LLM", st: "idle", sub: ""},
        {id: "guard", label: "Hard Guard", st: "idle", sub: ""},
        {id: "exec", label: "One-Shot OCO", st: "idle", sub: ""}
      ];
      var wires = ["idle", "idle", "idle", "idle", "idle"];
      var flowing = false;

      if (running || pos || pend) {
        var hasCycle = !!(s && (s.cycles > 0 || state !== "idle"));
        nodes[0].st = hasCycle ? "done" : "active";

        if (pos) {
          for (var i = 0; i < 5; i++) { nodes[i].st = "done"; wires[i] = "done"; }
          nodes[5].st = os.triggered ? "done" : "active";
          nodes[5].sub = os.triggered ? "BE 70%" : "OCO 15s";
          wires[4] = os.triggered ? "done" : "flow";
          flowing = !os.triggered;
        } else if (pend) {
          for (var j = 0; j < 5; j++) { nodes[j].st = "done"; wires[j] = "done"; }
          nodes[5].st = "warn";
          nodes[5].sub = String(pend.order_type || "").toLowerCase() === "limit" ? "LIMIT" : "WAIT";
          wires[4] = "warn-flow";
          flowing = true;
        } else if (state === "invalid") {
          nodes[0].st = "done"; nodes[1].st = "done"; nodes[2].st = "done";
          wires[0] = "done"; wires[1] = "done"; wires[2] = "done";
          nodes[3].st = "block"; nodes[3].sub = "INVALID";
          nodes[4].st = "muted"; nodes[5].st = "muted";
        } else if (state === "error" || state === "retryable") {
          nodes[0].st = state === "error" ? "block" : "warn";
          nodes[0].sub = state === "error" ? "ERR" : "RETRY";
          for (var k = 1; k < 6; k++) nodes[k].st = "muted";
        } else if (skip === "forecast_error") {
          nodes[0].st = "done"; nodes[1].st = "done";
          wires[0] = "done"; wires[1] = "done";
          nodes[2].st = "block"; nodes[2].sub = "ERR";
          nodes[3].st = "muted"; nodes[4].st = "muted"; nodes[5].st = "muted";
        } else if (skip === "light_gate_cooldown" || skip === "light_gate" || (state === "skipped" && g && !g.triggered)) {
          nodes[0].st = "done"; wires[0] = "done";
          nodes[1].st = "block";
          if (skip === "light_gate_cooldown") {
            nodes[1].sub = "COOLDOWN";
          } else if (g && g.blocked_reason) {
            nodes[1].sub = g.blocked_reason === "low_volatility" && g.metrics && g.metrics.micro_atr_pct != null
              ? "ATR " + Math.round(Number(g.metrics.micro_atr_pct)) + "%"
              : humanizeCode(g.blocked_reason);
          } else {
            nodes[1].sub = "BLOCKED";
          }
          for (var m = 2; m < 6; m++) nodes[m].st = "muted";
        } else if (guard && guard.evaluated && guard.allowed === false) {
          for (var n = 0; n < 4; n++) { nodes[n].st = "done"; wires[n] = "done"; }
          nodes[4].st = "block";
          nodes[4].sub = (guard.blocks && guard.blocks.length) ? humanizeCode(guard.blocks[0]) : "BLOCKED";
          nodes[5].st = "muted";
        } else if (llm && String(llm.raw_action || "").toUpperCase() === "HOLD") {
          nodes[0].st = "done"; nodes[1].st = "done"; nodes[2].st = "done";
          wires[0] = "done"; wires[1] = "done"; wires[2] = "done";
          nodes[3].st = "hold";
          var cNum = Number(llm.confidence);
          nodes[3].sub = "HOLD" + (isFinite(cNum) ? " " + cNum.toFixed(2) : "");
          nodes[4].st = "muted"; nodes[5].st = "muted";
        } else if (guard && guard.evaluated && guard.allowed === true) {
          for (var q = 0; q < 5; q++) { nodes[q].st = "done"; wires[q] = "done"; }
          nodes[5].st = "idle";
        } else if (skip === "not_macro_boundary") {
          nodes[0].st = "done"; nodes[0].sub = "15m wait";
          if (g) {
            wires[0] = "done";
            nodes[1].st = g.triggered ? "done" : "block";
            nodes[1].sub = g.triggered ? "PASS" : (g.blocked_reason === "low_volatility" && g.metrics && g.metrics.micro_atr_pct != null
              ? "ATR " + Math.round(Number(g.metrics.micro_atr_pct)) + "%"
              : humanizeCode(g.blocked_reason || "BLOCKED"));
          }
        }
      }

      if (inFlight) {
        flowing = true;
        for (var w = 0; w < wires.length; w++) wires[w] = "flow";
      }

      var parts = [];
      for (var idx = 0; idx < nodes.length; idx++) {
        var nd = nodes[idx];
        var subHtml = nd.sub ? '<span class="sp-sub">' + esc(nd.sub) + '</span>' : '';
        parts.push('<span class="sp-node st-' + nd.st + '" data-sp-node="' + nd.id + '"><span class="sp-ind"></span><span class="sp-lbl">' + esc(nd.label) + '</span>' + subHtml + '</span>');
        if (idx < wires.length) {
          var wc = wires[idx];
          parts.push('<span class="sp-wire st-' + wc + '" aria-hidden="true"><svg viewBox="0 0 22 10" width="22" height="10"><line class="sp-line" x1="0" y1="5" x2="15" y2="5"/><polygon class="sp-head" points="14,2 21,5 14,8"/></svg></span>');
        }
      }
      var cls = "strat-pipe" + (flowing ? " is-flowing" : "") + (inFlight ? " is-inflight" : "") + (!running && !pos && !pend ? " is-stopped" : "");
      return '<div class="' + cls + '" role="group" aria-label="Live strategy pipeline" title="Real-time strategy pipeline driven by pipeline_trace &amp; execution state">' + parts.join("") + '</div>';
    }
    function traceClock(ms) {
      if (!ms) return "—";
      try { return new Date(Number(ms)).toLocaleTimeString(); } catch (e) { return "—"; }
    }
    function pipelineTraceHtml(s) {
      var t = s && s.pipeline_trace;
      if (!t || !t.state) return "";
      var state = String(t.state || "idle");
      if (state === "idle" && !t.in_flight && !s.running && !s.stopping) return "";
      var labels = {idle: "no cycle yet", ok: "cycle ok", skipped: "cycle skipped",
                    invalid: "LLM invalid", retryable: "cycle retryable", error: "cycle error"};
      var label = labels[state] || state;
      var cls = (state === "error" || state === "invalid") ? "bear" :
                (state === "retryable" || t.in_flight) ? "warn" :
                state === "skipped" ? "neutral" : "bull";
      if (t.in_flight) label = "cycle running · last " + label;
      var bits = [];
      if (t.skip_reason) bits.push(humanizeCode(t.skip_reason));
      if (t.error) bits.push(t.error);
      if (t.retry_count) bits.push("retry " + t.retry_count);
      if (t.next_retry_at_ms) bits.push("next retry " + traceClock(t.next_retry_at_ms));
      if (t.elapsed_ms != null) bits.push(t.elapsed_ms + " ms");
      var g = t.gate;
      if (g) {
        var why = g.triggered
          ? (g.reasons || []).map(humanizeCode).join(", ")
          : humanizeCode(g.blocked_reason || "blocked");
        bits.push("last gate " + (g.triggered ? "pass" : "block") + (why ? ": " + why : "") +
                  (g.cutoff_ms ? " @" + traceClock(g.cutoff_ms) : ""));
        if (g.metrics && g.metrics.micro_atr_pct != null) bits.push("ATR pct " + g.metrics.micro_atr_pct);
      }
      var llm = t.llm;
      if (llm) {
        var act = String(llm.raw_action || llm.status || "unknown").toUpperCase();
        var conf = Number(llm.confidence);
        bits.push("last LLM " + act + (isFinite(conf) ? " · conf " + conf.toFixed(2) : ""));
      }
      var guard = t.guard;
      if (guard && guard.evaluated) {
        bits.push("last guard " + (guard.allowed ? "pass" : "block: " +
                  (guard.blocks || []).map(humanizeCode).join(", ")));
      }
      return '<div class="live-pipeline-trace">' + badge(label, cls) +
        (bits.length ? ' <span class="small muted">' + esc(bits.join(" · ")) + '</span>' : '') + '</div>';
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
      var os = (s && s.one_shot) || {};
      var osEnabled = !!(state === "open" && os.enabled);
      var osTriggered = !!(osEnabled && os.triggered);
      var lowLbl = g.hasRange ? (lowIsSl ? (osTriggered ? "BE " : "SL ") + fmt(sl, 2) : "TP " + fmt(tp, 2)) : "";
      var highLbl = g.hasRange ? (lowIsSl ? "TP " + fmt(tp, 2) : (osTriggered ? "BE " : "SL ") + fmt(sl, 2)) : "";
      var seg = "";
      if (hasMark && entryOn) {
        var from = Math.min(entryPct, markPct), width = Math.abs(markPct - entryPct);
        seg = '<span class="lane-seg ' + tone + '" style="left:' + from.toFixed(2) + '%;width:' + width.toFixed(2) + '%"></span>';
      }
      var osDot = "";
      var osHeadHtml = "";
      if (osEnabled) {
        if (osTriggered) {
          var pe = os.partial_exit || {};
          var osTag = pe.split_executed ? ("ONE-SHOT " + Math.round((os.partial_frac || 0.7) * 100) + "% DONE") : "BE ARMED";
          var osTip = pe.price ? ("Triggered @ " + fmt(pe.price, 2) + (pe.partial_qty ? " · closed " + fmt(pe.partial_qty, 4) : "")) : "One-Shot triggered";
          osHeadHtml = '<span class="badge bull" title="' + esc(osTip) + '">' + esc(osTag) + '</span>';
        } else if (os.trigger_price && isFinite(Number(os.trigger_price))) {
          var trigP = Number(os.trigger_price);
          var osPct = g.pct(trigP);
          if (osPct >= 0 && osPct <= 100) {
            osDot = '<span class="lane-dot oneshot" style="left:' + osPct.toFixed(2) + '%" title="' + esc("One-Shot +" + (os.trigger_r || 1) + "R (" + Math.round((os.partial_frac || 0.7) * 100) + "% partial + BE): " + fmt(trigP, 2)) + '"></span>';
          }
          osHeadHtml = '<span class="small muted mono" title="One-Shot partial TP + BE trigger price">1R ' + esc(fmt(trigP, 2)) + '</span>';
        }
      }
      var pendDistHtml = "";
      if (state === "pending" && otype === "limit" && hasMark && entry > 0) {
        var dPct = ((entry - mark) / mark) * 100;
        if (isFinite(dPct)) {
          pendDistHtml = '<span class="small muted mono" title="Distance from current mark to limit price">Δ ' + esc((dPct >= 0 ? "+" : "") + dPct.toFixed(2) + "%") + '</span>';
        }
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
      }
      var stateBadge = state === "pending" ? badge(otype === "limit" ? "LIMIT WAIT" : "PENDING", "warn") : badge("OPEN", "neutral");
      var markTxt = hasMark ? "mark " + fmt(mark, 2) : "mark unavailable — levels only";
      var planTxt = state === "pending" ? (otype === "limit" ? "limit " : "planned ") : "";
      var expTxt = (state === "pending" && pend.expires_ts) ? '<span class="small muted">expires ' + esc(new Date(pend.expires_ts).toLocaleTimeString()) + '</span>' : '';
      var head = '<div class="live-lane-head">' + stateBadge + '<span class="mono">' + esc(side + " " + fmt(qty, 4) + " · " + planTxt + fmt(entry, 2)) + '</span>' +
        protHtml + osHeadHtml + pendDistHtml + expTxt + (hasMark ? '<span class="mono small">' + esc(markTxt) + (s.mark_ts ? " (" + esc(new Date(s.mark_ts).toLocaleTimeString()) + ")" : "") + '</span>' : '<span class="small muted">' + esc(markTxt) + '</span>') + rHtml + '</div>';
      var aria = state.toUpperCase() + (state === "pending" ? " " + otype.toUpperCase() : "") + " " + side + " " + fmt(qty, 4) + " · " + (state === "pending" ? "limit/planned " : "entry ") + fmt(entry, 2) + " · " + markTxt +
        (g.hasRange ? " · " + (osTriggered ? "BE " : "SL ") + fmt(sl, 2) + " · TP " + fmt(tp, 2) : "") + (protHtml ? " · " + protHtml.replace(/<[^>]+>/g, "") : "");
      var zoneHtml = "";
      if (g.hasRange && entryOn) {
        var slPct = g.pct(sl), tpPct = g.pct(tp);
        var rLeft = Math.min(slPct, entryPct), rWidth = Math.abs(entryPct - slPct);
        var gLeft = Math.min(entryPct, tpPct), gWidth = Math.abs(tpPct - entryPct);
        zoneHtml = '<span class="lane-zone risk" style="left:' + rLeft.toFixed(2) + '%;width:' + rWidth.toFixed(2) + '%"></span>' +
          '<span class="lane-zone reward" style="left:' + gLeft.toFixed(2) + '%;width:' + gWidth.toFixed(2) + '%"></span>';
      }
      return '<div class="live-lane ' + state + (osTriggered ? ' oneshot-done' : '') + '" role="group" aria-label="' + esc(aria) + '" title="' + esc(aria) + '">' + head +
        '<div class="lane-row">' +
          '<span class="lane-lbl ' + lowClass + '">' + esc(lowLbl) + '</span>' +
          '<div class="lane"><div class="lane-track">' + zoneHtml + '</div>' + seg +
            osDot +
            (entryOn ? '<span class="lane-dot entry" style="left:' + entryPct.toFixed(2) + '%" title="' + esc((state === "pending" ? "Planned entry " : "Entry ") + fmt(entry, 2)) + '"></span>' : '') +
            (hasMark ? '<span class="lane-dot cur ' + tone + '" style="left:' + markPct.toFixed(2) + '%" title="' + esc("Mark " + fmt(mark, 2)) + '"></span>' : '') +
          '</div>' +
          '<span class="lane-lbl ' + highClass + '">' + esc(highLbl) + '</span>' +
        '</div></div>';
    }
    function renderAccount() {
      var a = accountData || {};
      var sessions = window.__liveSessions || {};
      var liveN = Number(a.live_running || 0);
      var paperN = Number(a.paper_running || 0);
      var runN = Number(a.running || 0);
      var stopping = a.stopping_symbols || [];
      var openN = Number(a.open_positions || 0);
      var pendingN = symbolList.filter(function (sym) {
        var s = sessions[sym];
        return !!(s && (s.pending || s.pending_order));
      }).length;

      var isPaperOnly = (paperN > 0 && liveN === 0) || (runN === 0 && liveMode === "paper");
      var isMixed = liveN > 0 && paperN > 0;
      var eqLabel = isMixed ? "Equity" : (isPaperOnly ? "Paper Equity" : "Live Equity");
      var eqMain = isPaperOnly
        ? (a.paper_equity_usdt == null ? "—" : "$" + fmt(a.paper_equity_usdt, 2))
        : (a.live_equity_usdt == null ? "—" : "$" + fmt(a.live_equity_usdt, 2));
      var eqSub = isMixed
        ? ("Paper " + (a.paper_equity_usdt == null ? "—" : "$" + fmt(a.paper_equity_usdt, 2)) + " · Separate ledgers")
        : (isPaperOnly ? "USDT · Simulated" : "USDT · Cross Margin");

      var engSubParts = [];
      if (liveN > 0) engSubParts.push(liveN + " live");
      if (paperN > 0) engSubParts.push(paperN + " paper");
      if (stopping.length) engSubParts.push("stopping " + stopping.join(","));
      var enabledN = symbolList.filter(function (sym) { return isSymbolEnabled(sym, sessions[sym]); }).length;
      var disabledN = Math.max(0, symbolList.length - enabledN);
      if (disabledN > 0) engSubParts.push(disabledN + " disabled");
      var engSub = engSubParts.length ? engSubParts.join(" · ") : "All stopped";

      var posMain = openN + " open";
      var posSubHtml = pendingN > 0
        ? '<span class="acc-sub warn">' + esc(pendingN + " pending") + '</span>'
        : '<span class="acc-sub">0 pending</span>';

      var openRisk = Number(a.open_risk_usdt || 0);
      var pendRisk = Number(a.pending_risk_usdt || 0);
      var notional = Number(a.notional_usdt || 0);
      var riskParts = [];
      if (pendRisk > 0) riskParts.push("Pending $" + fmt(pendRisk, 2));
      if (notional > 0) riskParts.push("Notional $" + fmt(notional, 0));
      var riskSub = riskParts.length ? riskParts.join(" · ") : "No active risk";

      var cards = [
        '<div class="stat acc-hero"><span class="label">' + esc(eqLabel) + '</span><span class="value mono acc-val-lg">' + esc(eqMain) + '</span><span class="acc-sub">' + esc(eqSub) + '</span></div>',
        '<div class="stat"><span class="label">Engines</span><span class="value mono acc-val"><span class="acc-dot' + (runN > 0 ? ' on' : '') + '"></span>' + esc(runN + " / " + enabledN) + '</span><span class="acc-sub">' + esc(engSub) + '</span></div>',
        '<div class="stat"><span class="label">Positions</span><span class="value mono acc-val">' + esc(posMain) + '</span>' + posSubHtml + '</div>',
        '<div class="stat"><span class="label">Risk Exposure</span><span class="value mono acc-val">$' + esc(fmt(openRisk, 2)) + '</span><span class="acc-sub">' + esc(riskSub) + '</span></div>'
      ];
      document.getElementById("live-account").innerHTML = '<div class="live-account-grid">' + cards.join("") + '</div>';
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
      var pipeHtml = stratPipeHtml(s);
      var cfgOpen = (!running && !stopping) || !!riskErr || !!capErr || !!configDrawerOpen[sym];
      var cfgSummary = 'Risk ' + (st.risk === "" ? "1.0" : st.risk) + '% · Cap ' + (st.cap ? "$" + st.cap : "equity") + (hasLiveSnap && s.equity_usdt != null ? ' · Eq $' + eqVal : '');
      var dbgBits = [
        'cycles ' + esc(s.cycles || 0),
        'last ' + esc(s.last_cycle_ts ? fmtTs(s.last_cycle_ts) : "—"),
        'session closed ' + esc(sessionClosed)
      ];
      if (s.run_id) dbgBits.push('run ' + esc(s.run_id));
      if (s.owner) dbgBits.push('owner ' + esc(s.owner));
      if (s.pending) dbgBits.push('pending ' + esc(s.pending));
      var runMetaHtml = '<div class="small muted mono" style="margin-top:6px">' + dbgBits.join(' · ') + '</div>';
      var toggleLocked = !!(running || stopping || s.pending || s.position);
      var toggleTitle = toggleLocked
        ? "Stop loop and resolve open/pending orders before disabling"
        : "Disable symbol (moves to bottom, skipped by Start All & hidden from Overview)";
      var toggleHtml = '<button type="button" role="switch" aria-checked="true" class="sym-toggle on" data-live-toggle="' + esc(sym) + '"' + (toggleLocked ? ' disabled' : '') + ' title="' + esc(toggleTitle) + '"><span class="sym-toggle-track"><span class="sym-toggle-thumb"></span></span></button>';
      var html = '<section class="card live-symbol-card mode-' + esc(smode) + '" data-live-section="' + esc(sym) + '">' +
        '<div class="live-symbol-head"><h3 class="mono">' + esc(sym) + '</h3>' + modePill(smode) + badgeState +
          '<span class="spacer"></span>' + toggleHtml +
          '<button type="button" class="btn ' + (isPaper ? 'primary' : 'danger') + ' sm" data-live-action="start" data-symbol="' + esc(sym) + '"' + startDisabled + ' title="' + esc(startTitle) + '">' + esc(startLabel) + '</button>' +
          '<button type="button" class="btn danger sm" data-live-action="stop" data-symbol="' + esc(sym) + '"' + stopDisabled + '>' + esc(stopLabel) + '</button></div>' +
        pipeHtml + pipelineTraceHtml(s) +
        alertHtml + positionLane(s) + holdChecks(s) +
        '<details class="live-config-drawer" data-live-config="' + esc(sym) + '"' + (cfgOpen ? ' open' : '') + '>' +
          '<summary class="live-config-summary"><span>⚙ Config</span><span class="mono muted">' + esc(cfgSummary) + '</span></summary>' +
          '<div class="live-fields">' +
            '<div class="field tight"><label class="lbl">Strategy</label><input class="input" value="LLM Strategy (1h Gate + One-Shot)" readonly tabindex="-1" title="1h Macro Bar → Light Gate → TimesFM → Gemini Flash → Hard Guard → 15s One-Shot ExitPolicy"></div>' +
            '<div class="field tight"><label class="lbl" for="live-risk-' + esc(sym) + '">Risk %</label><input class="input" id="live-risk-' + esc(sym) + '" data-live-input="risk" data-symbol="' + esc(sym) + '" type="number" min="0.1" max="100" step="0.1" value="' + esc(st.risk) + '" placeholder="1.0" inputmode="decimal" title="One decimal place, >0 and <=100. Blank = 1% default."' + disabled + '><div class="live-risk-error" data-live-risk-error="' + esc(sym) + '">' + esc(riskErr) + '</div></div>' +
            '<div class="field tight"><label class="lbl" for="live-cap-' + esc(sym) + '">Cap USDT <button type="button" class="info-tip" data-tip="Optional: blank = no cap (risk base = equity). Enter e.g. 500 to cap both risk base and max notional.">?</button></label><input class="input" id="live-cap-' + esc(sym) + '" data-live-input="cap" data-symbol="' + esc(sym) + '" type="number" min="0.01" step="0.01" value="' + esc(st.cap) + '" placeholder="blank = equity"' + disabled + '><div class="live-risk-error" data-live-cap-error="' + esc(sym) + '">' + esc(capErr) + '</div></div>' +
            '<div class="field tight"><label class="lbl" for="live-equity-' + esc(sym) + '">' + esc(isPaper ? "Paper Equity (USDT)" : "Realtime Equity (USDT)") + ' <button type="button" class="info-tip" data-tip="' + esc(isPaper ? 'Simulated paper equity ($1000 default). No Binance account is read.' : 'Read-only Binance Cross Margin equity fetched at Start and each cycle.') + '">?</button></label><div class="row live-equity-row" style="gap:6px;flex-wrap:nowrap"><input class="input" id="live-equity-' + esc(sym) + '" data-live-equity="' + esc(sym) + '" value="' + esc(eqInputVal) + '" placeholder="' + (isPaper ? "1000" : "—") + '"' + eqReadonly + eqAttrs + '></div><div class="live-risk-error" data-live-equity-error="' + esc(sym) + '"></div></div>' +
          '</div>' +
          runMetaHtml +
          '<div class="live-preview" data-live-preview="' + esc(sym) + '"><div class="live-preview-empty">' + (isPaper ? 'Start Paper to preview simulated size.' : 'Start Live to fetch realtime equity & preview size.') + '</div></div>' +
        '</details>' +
      '</section>';
      return html;
    }
    function renderDisabledSection(sym) {
      var st = getState(sym);
      var cfgHint = 'Risk ' + (st.risk === "" ? "1.0" : st.risk) + '% · Cap ' + (st.cap ? "$" + st.cap : "equity");
      return '<section class="card live-symbol-card is-disabled" data-live-section="' + esc(sym) + '">' +
        '<div class="live-symbol-head" style="margin-bottom:0">' +
          '<h3 class="mono">' + esc(sym) + '</h3>' + badgeText("DISABLED", "neutral") +
          '<span class="small muted">' + esc(cfgHint) + ' · skipped by Start All</span>' +
          '<span class="spacer"></span>' +
          '<button type="button" role="switch" aria-checked="false" class="sym-toggle" data-live-toggle="' + esc(sym) + '" title="Enable ' + esc(sym) + ' for Live &amp; Overview"><span class="sym-toggle-track"><span class="sym-toggle-thumb"></span></span></button>' +
        '</div>' +
      '</section>';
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
      var hint = anyRun ? "Mode locked while active · Stop all to switch." : (liveMode === "paper"
        ? "Simulated fills · same analysis & sizing · no real orders."
        : (!liveAvailable ? "Binance credentials missing — Paper Live works." : "Real Binance Cross Margin orders."));
      var lockAttr = anyRun ? ' disabled title="Stop all active loops and resolve pending/open orders before switching mode"' : "";
      bar.innerHTML = '<div class="exec-segmented" role="tablist" aria-label="Execution mode">' +
          '<button type="button" role="tab" aria-selected="' + (liveMode === "paper") + '" class="exec-seg paper' + (liveMode === "paper" ? " active" : "") + '" data-exec-mode="paper"' + lockAttr + '><span class="exec-seg-title">Paper Live</span></button>' +
          '<button type="button" role="tab" aria-selected="' + (liveMode === "live") + '" class="exec-seg live' + (liveMode === "live" ? " active" : "") + '" data-exec-mode="live"' + lockAttr + '><span class="exec-seg-title">Live</span></button>' +
        '</div><div class="live-mode-hint">' + esc(hint) + '</div>';
      document.querySelectorAll("#live-mode-bar [data-exec-mode]").forEach(function (b) { b.onclick = function () { setLiveMode(b.getAttribute("data-exec-mode")); }; });
      var note = document.getElementById("live-mode-note");
      if (note) {
        note.innerHTML = (paperRun.length && liveRun.length)
          ? ('<span>Mixed mode active — Live: <span class="mono">' + esc(liveRun.join(", ")) + '</span> · Paper: <span class="mono">' + esc(paperRun.join(", ")) + '</span></span>')
          : "";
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
      presetsDoc = d.presets || {active_preset: "default", preset_names: ["default"], symbols: {}};
      var presetSyms = (presetsDoc && presetsDoc.symbols) || {};
      symbolList.forEach(function (sym) {
        var st = getState(sym);
        var x = sessions[sym];
        if (!dirty[sym] && presetSyms[sym]) {
          var pr = presetSyms[sym];
          if (!presetsHydrated) {
            if (pr.risk_pct != null) st.risk = String(pr.risk_pct);
            if (pr.cap_usdt != null) st.cap = String(pr.cap_usdt);
            if (pr.strategy_mode) st.strategy = String(pr.strategy_mode);
          }
          st.enabled = pr.enabled !== false;
        }
        if (x) {
          if (x.risk_pct_override != null) st.risk = String(x.risk_pct_override);
          if (x.cap_usdt != null) st.cap = String(x.cap_usdt);
          if (x.mode === "paper" && x.equity_usdt != null) st.equity = String(x.equity_usdt);
          if (x.strategy_mode) st.strategy = String(x.strategy_mode);
        }
      });
      presetsHydrated = true;
      var visible = {}; Object.keys(sessions).forEach(function (k) { var x = sessions[k] || {}; if (x.running || x.stopping || (x.mode || "live") === liveMode) visible[k] = x; });
      var enabledSyms = symbolList.filter(function (sym) { return isSymbolEnabled(sym, visible[sym]); });
      var disabledSyms = symbolList.filter(function (sym) { return !isSymbolEnabled(sym, visible[sym]); });
      renderBatchBar(sessions);
      var secHtml = enabledSyms.map(function (sym) { return renderSection(sym, visible[sym]); }).join("");
      if (disabledSyms.length) {
        secHtml += '<div class="live-disabled-divider"><span>Disabled (' + disabledSyms.length + ')</span><span class="small muted">Skipped by Start All · hidden from Overview · history preserved</span></div>' +
          disabledSyms.map(renderDisabledSection).join("");
      }
      document.getElementById("live-sections").innerHTML = secHtml || '<div class="card"><div class="empty">No symbols.</div></div>';
      renderAccount();
      try {
        var a = await api("/api/audits?basis=actual&limit=8");
        document.getElementById("live2-actual").innerHTML = (a.rows || []).map(function (r) { return '<tr><td class="mono" data-label="Time">' + esc(fmtTs(r.exit_ts || r.ts)) + '</td><td class="mono" data-label="Symbol">' + esc(r.symbol) + '</td><td class="mono" data-label="Release">' + esc(r.release || "—") + '</td><td data-label="Side">' + sideBadge(r.side) + '</td><td data-label="Outcome">' + outcomeBadge(r.exit_reason) + '</td><td class="num mono" data-label="R">' + rowNum(r.pnl_r) + '</td><td data-label="Basis">' + actualBadge(r) + '</td></tr>'; }).join("") || '<tr><td colspan="7" class="muted">No actual audits yet.</td></tr>';
      } catch (e) { /* keep */ }
      await Promise.all(enabledSyms.map(function (sym) { return preview(sym, false); }));
    }
    function renderBatchBar(sessions) {
      var bar = document.getElementById("live-batch-bar"); if (!bar) return;
      var idleSyms = symbolList.filter(function (sym) {
        var x = sessions[sym] || {};
        return isSymbolEnabled(sym, x) && !(x.running || x.stopping || x.pending || x.position);
      });
      var runningSyms = symbolList.filter(function (sym) {
        var x = sessions[sym] || {};
        return !!(x.running || x.stopping);
      });
      var isPaper = liveMode === "paper";
      var startDis = (!idleSyms.length || (!isPaper && !liveAvailable)) ? " disabled" : "";
      var stopDis = !runningSyms.length ? " disabled" : "";
      bar.innerHTML =
        '<button type="button" class="btn sm" id="live-save-preset" title="Save current Cap / Risk % / Enabled settings">Save</button>' +
        '<button type="button" class="btn ' + (isPaper ? 'primary' : 'danger') + ' sm" id="live-start-all"' + startDis + '>Start All' + (idleSyms.length ? ' (' + idleSyms.length + ')' : '') + '</button>' +
        '<button type="button" class="btn danger sm" id="live-stop-all"' + stopDis + '>Stop All' + (runningSyms.length ? ' (' + runningSyms.length + ')' : '') + '</button>' +
        '<span class="small muted" id="live-batch-msg"></span>';
      var saveBtn = document.getElementById("live-save-preset");
      var startAllBtn = document.getElementById("live-start-all");
      var stopAllBtn = document.getElementById("live-stop-all");
      if (saveBtn) saveBtn.onclick = function () { savePresets("default"); };
      if (startAllBtn) startAllBtn.onclick = startAllSymbols;
      if (stopAllBtn) stopAllBtn.onclick = stopAllSymbols;
    }
    function buildOverrides() {
      var ov = {};
      for (var i = 0; i < symbolList.length; i++) {
        var sym = symbolList[i];
        var err = riskErrorFor(sym) || capErrorFor(sym);
        if (err) throw new Error(sym + ": " + err);
        var st = getState(sym);
        ov[sym] = {
          risk_pct: st.risk === "" ? 1.0 : Number(st.risk),
          cap_usdt: st.cap === "" ? null : Number(st.cap),
          strategy_mode: "llm",
          enabled: st.enabled !== false,
        };
      }
      return ov;
    }
    async function toggleSymbolEnabled(sym) {
      var sessions = window.__liveSessions || {};
      var cur = sessions[sym] || {};
      var currentlyEnabled = isSymbolEnabled(sym, cur);
      if (currentlyEnabled && (cur.running || cur.stopping || cur.pending || cur.position)) {
        alert("Stop loop and resolve open/pending orders before disabling " + sym + ".");
        return;
      }
      var nextEnabled = !currentlyEnabled;
      getState(sym).enabled = nextEnabled;
      try {
        var entry = {};
        entry[sym] = {enabled: nextEnabled};
        presetsDoc = await api("/api/live/presets", {
          method: "POST",
          headers: {"Content-Type": "application/json", Accept: "application/json"},
          body: JSON.stringify({name: "default", symbols: entry}),
        });
        await load();
        var msg = document.getElementById("live-batch-msg");
        if (msg) msg.textContent = sym + (nextEnabled ? " enabled" : " disabled");
      } catch (e) {
        getState(sym).enabled = currentlyEnabled;
        alert("Toggle " + sym + " failed: " + e.message);
      }
    }
    async function savePresets(targetName) {
      var msg = document.getElementById("live-batch-msg");
      try {
        var symsPayload = buildOverrides();
        var body = {name: targetName || "default", symbols: symsPayload};
        presetsDoc = await api("/api/live/presets", {
          method: "POST",
          headers: {"Content-Type": "application/json", Accept: "application/json"},
          body: JSON.stringify(body),
        });
        dirty = {};
        renderBatchBar(window.__liveSessions || {});
        var msg2 = document.getElementById("live-batch-msg");
        if (msg2) msg2.textContent = "Saved";
        else if (msg) msg.textContent = "Saved";
      } catch (e) { alert("Save failed: " + e.message); }
    }
    async function startAllSymbols() {
      var sessions = window.__liveSessions || {};
      var targets = symbolList.filter(function (sym) {
        var x = sessions[sym] || {};
        return isSymbolEnabled(sym, x) && !(x.running || x.stopping || x.pending || x.position);
      });
      if (!targets.length) return;
      var ov;
      try { ov = buildOverrides(); } catch (e) { alert("Fix inputs first: " + e.message); return; }
      var isPaper = liveMode === "paper";
      if (!isPaper && !liveAvailable) { alert("LIVE not configured — use Paper Live instead."); return; }
      var lines = targets.map(function (s) {
        var c = ov[s];
        return "  • " + s + ": cap=" + (c.cap_usdt == null ? "equity" : "$" + c.cap_usdt) + ", risk=" + c.risk_pct + "%, " + c.strategy_mode.toUpperCase();
      }).join("\n");
      var header = isPaper
        ? ("START PAPER LIVE for " + targets.length + " symbols?\nSimulated fills only; no real Binance orders.\n")
        : ("START REAL-MONEY LIVE for " + targets.length + " symbols?\nBinance Spot Margin Cross — real orders will be sent on the next cycle!\n");
      if (!window.confirm(header + "\n" + lines)) return;
      try {
        var res = await api("/api/live/start-all", {
          method: "POST",
          headers: {"Content-Type": "application/json", Accept: "application/json"},
          body: JSON.stringify({mode: isPaper ? "paper" : "live", symbols: targets, overrides: ov}),
        });
        await load();
        var errs = res && res.errors ? Object.keys(res.errors) : [];
        if (errs.length) alert("Some symbols failed to start:\n" + errs.map(function (k) { return k + ": " + res.errors[k]; }).join("\n"));
      } catch (e) { alert("Start All failed: " + e.message); }
    }
    async function stopAllSymbols() {
      var sessions = window.__liveSessions || {};
      var running = symbolList.filter(function (sym) {
        var x = sessions[sym] || {};
        return !!(x.running || x.stopping);
      });
      if (!running.length) return;
      if (!window.confirm("STOP ALL " + running.length + " running loops (" + running.join(", ") + ")?\nExisting positions and Binance SL/TP/OCO orders are NOT auto-closed.")) return;
      try {
        await api("/api/live/stop-all", {
          method: "POST",
          headers: {"Content-Type": "application/json", Accept: "application/json"},
          body: JSON.stringify({symbols: running}),
        });
        await load();
      } catch (e) { alert("Stop All failed: " + e.message); }
    }
    async function startSymbol(sym) {
      var isPaper = liveMode === "paper";
      var err = riskErrorFor(sym); var capErr = capErrorFor(sym);
      if (err || capErr) { alert("Fix inputs first: " + (err || capErr)); return; }
      var st = getState(sym); var risk = st.risk === "" ? 1.0 : Number(st.risk); var cap = st.cap === "" ? null : Number(st.cap); var strat = "llm";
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
    sectionsEl.addEventListener("toggle", function (ev) {
      var det = ev.target;
      if (det && det.getAttribute && det.hasAttribute("data-live-config")) {
        configDrawerOpen[det.getAttribute("data-live-config")] = !!det.open;
      }
    }, true);
    sectionsEl.addEventListener("click", function (ev) {
      var tog = ev.target.closest ? ev.target.closest("[data-live-toggle]") : null;
      if (tog) { toggleSymbolEnabled(tog.getAttribute("data-live-toggle")); return; }
      var b = ev.target.closest ? ev.target.closest("[data-live-action]") : null; if (!b) return;
      var sym = b.getAttribute("data-symbol"); var act = b.getAttribute("data-live-action");
      if (act === "start") startSymbol(sym);
      else if (act === "stop") stopSymbol(sym);
    });
    sectionsEl.addEventListener("input", function (ev) {
      var t = ev.target; var kind = t.getAttribute ? t.getAttribute("data-live-input") : null; if (!kind) return;
      var sym = t.getAttribute("data-symbol"); var st = getState(sym); st[kind] = t.value; dirty[sym] = true;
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


  window.BSDashPages = window.BSDashPages || {};
  window.BSDashPages.live = initLive;
})();
