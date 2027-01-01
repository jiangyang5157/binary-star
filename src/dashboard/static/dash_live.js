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
    var liveAvailable = false, state = {}, dirty = {}, configDrawerOpen = {}, prevNums = {}, justToggledSym = null, presetsHydrated = false, presetsDoc = null, symbolList = [], accountData = {}, livePollInFlight = false;
    function tickFlashClass(key, val) {
      if (val == null || !isFinite(Number(val))) return "";
      var n = Number(val);
      var prev = prevNums[key];
      prevNums[key] = n;
      if (prev == null || Math.abs(n - prev) <= 1e-9) return "";
      return n > prev ? " tick-up" : " tick-down";
    }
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
    function resolveActiveStage(t) {
      if (!t || !t.in_flight) return null;
      var st = String(t.active_stage || "").toLowerCase();
      if (st === "feed" || st === "wait_peer" || st === "gate" || st === "forecast" || st === "llm") return st;
      var mins = new Date().getUTCMinutes();
      return mins < 3 ? "llm" : "feed";
    }
    function stratPipeHtml(s) {
      var running = !!(s && (s.running || s.stopping));
      var t = (s && s.pipeline_trace) || {};
      var state = String(t.state || "idle");
      var inFlight = !!t.in_flight;
      var activeStage = resolveActiveStage(t);
      var pos = s && s.position;
      var pend = s && s.pending_order;
      var os = (s && s.one_shot) || {};
      var g = t.gate || null;
      var llm = t.llm || null;
      var guard = t.guard || null;
      var skip = String(t.skip_reason || "");

      var tf = (window.__liveTimeframe) || {};
      var microTf = String(tf.micro || "15m");
      var nodes = [
        {id: "bar", label: "Feed", st: "idle", sub: ""},
        {id: "gate", label: "Gate", st: "idle", sub: ""},
        {id: "timesfm", label: "TimesFM", st: "idle", sub: ""},
        {id: "llm", label: "LLM", st: "idle", sub: ""},
        {id: "guard", label: "Guard", st: "idle", sub: ""},
        {id: "exec", label: "OCO", st: "idle", sub: ""}
      ];
      var wires = ["idle", "idle", "idle", "idle", "idle"];
      var flowing = false;

      if (running || pos || pend) {
        var hasCycle = !!(s && (s.cycles > 0 || state !== "idle"));
        nodes[0].st = hasCycle ? "done" : "active";

        if (pos) {
          for (var i = 0; i < 5; i++) { nodes[i].st = "done"; wires[i] = "done"; }
          nodes[5].st = os.triggered ? "done" : "active";
          var actSec = Math.round(Number(s.active_tick_seconds || s.current_tick_seconds || 5));
          nodes[5].sub = os.triggered ? ("BE " + Math.round((os.partial_frac || 0.7) * 100) + "%") : ("OCO " + actSec + "s");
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
          nodes[1].st = skip === "light_gate_cooldown" ? "hold" : "skip";
          if (skip === "light_gate_cooldown") {
            nodes[1].sub = "CD";
          } else if (g && g.blocked_reason) {
            nodes[1].sub = g.blocked_reason === "low_volatility" && g.metrics && g.metrics.micro_atr_pct != null
              ? "ATR " + Math.round(Number(g.metrics.micro_atr_pct)) + "%"
              : humanizeCode(g.blocked_reason);
          } else {
            nodes[1].sub = "SKIP";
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
          nodes[0].st = "done"; nodes[0].sub = microTf;
          if (g) {
            wires[0] = "done";
            nodes[1].st = g.triggered ? "done" : "skip";
            nodes[1].sub = g.triggered ? "PASS" : (g.blocked_reason === "low_volatility" && g.metrics && g.metrics.micro_atr_pct != null
              ? "ATR " + Math.round(Number(g.metrics.micro_atr_pct)) + "%"
              : humanizeCode(g.blocked_reason || "SKIP"));
          }
        }
      }

      var cdRaw = (!pos && !pend && t.cooldown && t.cooldown.active) ? Number(t.cooldown.until_ms || 0) : 0;
      var cdUntil = cdRaw >= 1e14 ? Math.floor(cdRaw / 1000) : cdRaw;
      var cd = (cdUntil > Date.now()) ? t.cooldown : null;
      if (cd && !inFlight) {
        var cdM = Math.max(1, Math.round((cdUntil - Date.now()) / 60000));
        var cdS = cdM >= 60 ? (Math.floor(cdM / 60) + "h" + (cdM % 60 ? (cdM % 60) + "m" : "")) : (cdM + "m");
        nodes[1].st = cd.kind === "order" ? "warn" : "hold";
        nodes[1].sub = (cd.kind === "order" ? "ORD CD " : "HOLD CD ") + cdS;
      }

      var lease = (s && s.lease) || {};
      var leasePaused = lease.status === "held_by_other" || lease.status === "unclean_other";
      if (leasePaused) {
        nodes[0].st = "hold"; nodes[0].sub = "LEASE";
        inFlight = false;
      }
      if (inFlight && activeStage) {
        flowing = true;
        if (activeStage === "feed") {
          nodes[0].st = "active";
          nodes[0].sub = "SYNC";
        } else if (activeStage === "wait_peer") {
          nodes[0].st = "done"; wires[0] = "flow";
          nodes[1].st = "hold"; nodes[1].sub = "PEER";
        } else if (activeStage === "gate") {
          nodes[0].st = "done"; wires[0] = "flow";
          nodes[1].st = "active"; nodes[1].sub = "CHECK";
        } else if (activeStage === "forecast") {
          nodes[0].st = "done"; wires[0] = "done";
          nodes[1].st = "done"; wires[1] = "flow";
          nodes[2].st = "active"; nodes[2].sub = "CALC";
        } else if (activeStage === "llm") {
          nodes[0].st = "done"; wires[0] = "done";
          nodes[1].st = "done"; wires[1] = "done";
          nodes[2].st = "done"; wires[2] = "warn-flow";
          nodes[3].st = "warn"; nodes[3].sub = "THINK";
        }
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
      var cls = "strat-pipe" + (flowing ? " is-flowing" : "") + (inFlight ? " is-inflight" : "") + ((!running && !pos && !pend) || leasePaused ? " is-stopped" : "");
      return '<div class="' + cls + '" role="group" aria-label="Live strategy pipeline" title="Real-time strategy pipeline driven by pipeline_trace &amp; execution state">' + parts.join("") + '</div>';
    }
    function traceClock(ms) {
      if (!ms) return "—";
      try { return new Date(Number(ms)).toLocaleTimeString([], {hour: "2-digit", minute: "2-digit"}); } catch (e) { return "—"; }
    }
    function pipelineTraceHtml(s) {
      var lease = (s && s.lease) || {};
      var leaseSt = String(lease.status || "");
      if (leaseSt === "held_by_other" || leaseSt === "unclean_other") {
        var holderLbl = String(lease.holder || "peer").replace(/_/g, "/");
        var isUnclean = leaseSt === "unclean_other";
        var lBadge = badge(isUnclean ? ("peer check · " + holderLbl) : ("held by " + holderLbl), isUnclean ? "warn" : "neutral");
        var lTxt = isUnclean
          ? ("Fail-closed: " + holderLbl + " exited while active; awaiting recovery or flat exchange")
          : ("Dynamic trade lease owned by " + holderLbl + " · paused (0 LLM tokens)");
        return '<div class="live-pipeline-trace">' + lBadge + '<span class="lpt-text mono">' + esc(lTxt) + '</span></div>';
      }
      var t = s && s.pipeline_trace;
      if (!t || !t.state) return "";
      var state = String(t.state || "idle");
      if (state === "idle" && !t.in_flight && !s.running && !s.stopping) return "";
      var activeStage = resolveActiveStage(t);
      var skip = String(t.skip_reason || "");
      var g = t.gate || null;
      var llm = t.llm || null;
      var guard = t.guard || null;
      var guardBlocked = !!(guard && guard.evaluated && guard.allowed === false);
      var cdTRaw = (t.cooldown && t.cooldown.active) ? Number(t.cooldown.until_ms || 0) : 0;
      var cdTUntil = cdTRaw >= 1e14 ? Math.floor(cdTRaw / 1000) : cdTRaw;
      var cdT = cdTUntil > Date.now() ? t.cooldown : null;

      // Only show a prominent badge for active runs or actionable faults/blocks;
      // normal quiet skips render as one crisp, zero-duplication status line.
      var badgeHtml = "";
      if (t.in_flight) {
        var stageMap = {feed: "syncing feed", wait_peer: "waiting HTF peer", gate: "checking gate", forecast: "running TimesFM", llm: "LLM thinking"};
        badgeHtml = badge(stageMap[activeStage] || "running", activeStage === "llm" ? "warn" : "bull");
      } else if (state === "error" || state === "invalid") {
        badgeHtml = badge(state === "invalid" ? "LLM invalid" : "cycle error", "bear");
      } else if (state === "retryable") {
        badgeHtml = badge("retrying", "warn");
      } else if (guardBlocked) {
        badgeHtml = badge("guard blocked", "bear");
      }

      var bits = [];
      if (t.error) bits.push(t.error);
      if (t.retry_count) bits.push("retry " + t.retry_count);
      if (t.next_retry_at_ms) bits.push("next " + traceClock(t.next_retry_at_ms));
      if (guardBlocked && guard.blocks && guard.blocks.length) {
        bits.push(guard.blocks.map(humanizeCode).join(", "));
      }
      if (g) {
        if (skip === "light_gate_cooldown") {
          bits.push("Cooldown skipped" + (g.cutoff_ms ? " · " + traceClock(g.cutoff_ms) : ""));
        } else if (!g.triggered) {
          var why = humanizeCode(g.blocked_reason || "filtered");
          bits.push("Gate · " + why + (g.cutoff_ms ? " · " + traceClock(g.cutoff_ms) : ""));
        } else if (g.reasons && g.reasons.length && !llm) {
          bits.push("Gate · " + g.reasons.map(humanizeCode).join(", ") + (g.cutoff_ms ? " · " + traceClock(g.cutoff_ms) : ""));
        }
      }
      if (skip && skip !== "not_macro_boundary" && skip !== "open_position" && skip !== "light_gate_cooldown" && skip !== "light_gate_filtered") {
        bits.push(humanizeCode(skip));
      }
      if (llm) {
        var act = String(llm.raw_action || llm.status || "unknown").toUpperCase();
        var conf = Number(llm.confidence);
        bits.push("LLM " + act + (isFinite(conf) ? " (" + conf.toFixed(2) + ")" : "") +
                  (llm.cutoff_ms ? " · " + traceClock(llm.cutoff_ms) : ""));
      }
      if (cdT) {
        bits.push((cdT.kind === "order" ? "Order CD" : "Hold CD") + " → " + traceClock(cdTUntil) +
                  (cdT.bypassable ? " (fresh event bypasses)" : ""));
      }
      if (!badgeHtml && !bits.length) {
        if (state === "idle") bits.push("Awaiting next bar");
        else return "";
      }
      return '<div class="live-pipeline-trace">' + badgeHtml +
        (bits.length ? '<span class="lpt-text mono">' + esc(bits.join(" · ")) + '</span>' : '') + '</div>';
    }
    function laneGeometry(entry, sl, tp, mark, longSide) {
      var isLong = longSide !== false;
      var hasRange = sl > 0 && tp > 0 && (isLong ? (tp - sl) > 1e-9 : (sl - tp) > 1e-9);
      if (hasRange) {
        var lo = isLong ? sl : tp;
        var hi = isLong ? tp : sl;
        var span = hi - lo;
        return {
          lo: lo,
          hi: hi,
          hasRange: true,
          pct: function (v) {
            return ((v - lo) / span) * 100;
          },
        };
      }
      var lo = Math.min(entry, mark || entry), hi = Math.max(entry, mark || entry);
      var pad = (hi - lo) * 0.12 || entry * 0.001 || 1;
      lo -= pad; hi += pad;
      if (!(hi > lo)) return null;
      return {
        lo: lo,
        hi: hi,
        hasRange: false,
        pct: function (v) { return ((v - lo) / (hi - lo)) * 100; },
      };
    }
    function positionLane(s) {
      var p = s && s.position;
      var pend = s && s.pending_order;
      var state = p && Number(p.entry) > 0 ? "open" : (pend && (Number(pend.limit_price) > 0 || Number(pend.entry_ref) > 0) ? "pending" : "");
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
      var longSide = side !== "SHORT";
      var qty = Number(state === "open" ? p.qty : pend.qty || 0);
      var otype = state === "pending" ? String(pend.order_type || "market").toLowerCase() : "market";
      var entry = Number(state === "open" ? p.entry : (pend.limit_price != null ? pend.limit_price : pend.entry_ref));
      var sl = Number((state === "open" ? p.stop_loss : pend.stop_loss) || 0);
      var origSl = (state === "open" && p.orig_sl != null && isFinite(Number(p.orig_sl)) && Number(p.orig_sl) > 0) ? Number(p.orig_sl) : sl;
      var tp = Number((state === "open" ? p.take_profit : pend.take_profit) || 0);
      var mark = Number((state === "open" ? (p.mark_price || s.mark_price) : s.mark_price) || 0);
      var hasMark = isFinite(mark) && mark > 0;
      var anchorSl = origSl > 0 ? origSl : sl;
      var g = laneGeometry(entry, anchorSl, tp, hasMark ? mark : 0, longSide);
      if (!g) return "";
      var clampPct = function (v) { return Math.max(0, Math.min(100, v)); };
      var entryPct = g.pct(entry);
      var entryOn = entryPct >= 0 && entryPct <= 100;
      var markPct = hasMark ? clampPct(g.pct(mark)) : null;
      var tone = state === "pending" ? "pending" : (longSide ? mark >= entry : mark <= entry) ? "ok" : "bad";
      var os = (s && s.one_shot) || {};
      var osEnabled = !!(state === "open" && os.enabled);
      var osTriggered = !!(osEnabled && os.triggered);
      var slProtected = osTriggered || (state === "open" && sl > 0 && entry > 0 && (longSide ? sl >= entry : sl <= entry));
      var slPct = (g.hasRange && sl > 0) ? clampPct(g.pct(sl)) : 0;
      function laneDistPct(target, refMark) {
        if (!hasMark || !(target > 0) || !(refMark > 0)) return "";
        var dp = ((target - refMark) / refMark) * 100;
        if (!isFinite(dp)) return "";
        return " (" + (dp >= 0 ? "+" : "") + dp.toFixed(Math.abs(dp) >= 10 ? 1 : 2) + "%)";
      }
      var slLblTxt = g.hasRange ? ((osTriggered ? "BE " : "SL ") + fmt(sl, 2) + laneDistPct(sl, mark)) : "";
      var tpLblTxt = g.hasRange ? (longSide ? ("TP " + fmt(tp, 2) + laneDistPct(tp, mark) + " →") : ("← TP " + fmt(tp, 2) + laneDistPct(tp, mark))) : "";

      var seg = "";
      if (hasMark && entryOn) {
        var from = Math.min(entryPct, markPct), width = Math.abs(markPct - entryPct);
        var segExtra = (state === "open" && slProtected && tone === "ok") ? " be-locked" : "";
        seg = '<span class="lane-seg ' + tone + segExtra + '" style="left:' + from.toFixed(2) + '%;width:' + width.toFixed(2) + '%"></span>';
      }

      var osDot = "";
      var osHeadHtml = "";
      var midLbl = "";
      var midCls = "mid";
      var riskDist = anchorSl > 0 ? Math.abs(entry - anchorSl) : 0;
      var trigP = (os.trigger_price && isFinite(Number(os.trigger_price)) && Number(os.trigger_price) > 0)
        ? Number(os.trigger_price)
        : (osTriggered && riskDist > 1e-12 ? (longSide ? entry + (os.trigger_r || 1) * riskDist : entry - (os.trigger_r || 1) * riskDist) : 0);
      var osInRange = false;
      if (osEnabled && trigP > 0 && g.hasRange) {
        var osPct = g.pct(trigP);
        if (osPct >= 0 && osPct <= 100) {
          osInRange = true;
          var osTipTxt = osTriggered
            ? ("One-Shot +" + (os.trigger_r || 1) + "R locked @ " + fmt((os.partial_exit && os.partial_exit.price) || trigP, 2))
            : ("One-Shot +" + (os.trigger_r || 1) + "R (" + Math.round((os.partial_frac || 0.7) * 100) + "% partial + BE): " + fmt(trigP, 2));
          osDot = '<span class="lane-dot oneshot' + (osTriggered ? ' done' : '') + '" style="left:' + osPct.toFixed(2) + '%" title="' + esc(osTipTxt) + '"></span>';
        }
      }
      if (osEnabled) {
        if (osTriggered) {
          var pe = os.partial_exit || {};
          var osTag = pe.split_executed ? ("ONE-SHOT " + Math.round((os.partial_frac || 0.7) * 100) + "% DONE") : "BE ARMED";
          var osTip = pe.price ? ("Triggered @ " + fmt(pe.price, 2) + (pe.partial_qty ? " · closed " + fmt(pe.partial_qty, 4) : "")) : "One-Shot triggered";
          osHeadHtml = '<span class="badge teal" title="' + esc(osTip) + '">' + esc(osTag) + '</span>';
          midLbl = "1S +" + (os.trigger_r || 1) + "R ✓";
          midCls = "mid be";
        } else if (trigP > 0 && (!g.hasRange || osInRange)) {
          midLbl = "1S " + fmt(trigP, 2) + laneDistPct(trigP, mark);
          midCls = "mid os";
        }
      }
      var pendDistHtml = "";
      if (state === "pending" && otype === "limit" && hasMark && entry > 0) {
        var dPct = ((entry - mark) / mark) * 100;
        if (isFinite(dPct)) {
          var dStr = (dPct >= 0 ? "+" : "") + dPct.toFixed(2) + "%";
          midLbl = "◆ " + dStr + " to fill";
          midCls = "mid pend";
        }
      }
      if (!midLbl && g.hasRange) {
        midLbl = (state === "pending" ? "◆ " : "Ent ") + fmt(entry, 2);
      }

      var rHtml = "";
      var symKey = (s && s.symbol) || "";
      if (state === "open" && hasMark) {
        var risk = anchorSl > 0 ? Math.abs(entry - anchorSl) : 0;
        if (risk > 1e-12) {
          var rv = longSide ? (mark - entry) / risk : (entry - mark) / risk;
          if (isFinite(rv)) {
            var rFlash = symKey ? tickFlashClass("unrl:" + symKey, Math.round(rv * 100) / 100) : "";
            rHtml = '<span class="lane-r ' + (rv >= 0 ? "ok" : "bad") + (slProtected && rv >= 0 ? " be" : "") + rFlash + '">' + (rv >= 0 ? "+" : "") + rv.toFixed(2) + 'R unrl</span>';
          }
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
      var sideBadge = badge(longSide ? "LONG ▲" : "SHORT ▼", longSide ? "bull" : "bear");
      var markTxt = hasMark ? "mark " + fmt(mark, 2) : "mark unavailable — levels only";
      var planTxt = state === "pending" ? (otype === "limit" ? "limit " : "planned ") : "";
      var expTxt = (state === "pending" && pend.expires_ts) ? '<span class="small muted">expires ' + esc(new Date(pend.expires_ts).toLocaleTimeString()) + '</span>' : '';
      var markFlash = (hasMark && symKey) ? tickFlashClass("mark:" + symKey, mark) : "";
      var head = '<div class="live-lane-head">' + stateBadge + sideBadge + '<span class="mono">' + esc(fmt(qty, 4) + " · " + planTxt + fmt(entry, 2)) + '</span>' +
        protHtml + osHeadHtml + pendDistHtml + expTxt + (hasMark ? '<span class="mono small' + markFlash + '">' + esc(markTxt) + (s.mark_ts ? " (" + esc(new Date(s.mark_ts).toLocaleTimeString()) + ")" : "") + '</span>' : '<span class="small muted">' + esc(markTxt) + '</span>') + rHtml + '</div>';
      var aria = state.toUpperCase() + (state === "pending" ? " " + otype.toUpperCase() : "") + " " + side + " " + fmt(qty, 4) + " · " + (state === "pending" ? "limit/planned " : "entry ") + fmt(entry, 2) + " · " + markTxt +
        (g.hasRange ? " · " + (osTriggered ? "BE " : "SL ") + fmt(sl, 2) + " · TP " + fmt(tp, 2) : "") + (protHtml ? " · " + protHtml.replace(/<[^>]+>/g, "") : "");

      var zoneHtml = "";
      var beDot = "";
      var slCapDot = "";
      if (g.hasRange && entryOn) {
        var gCls = slProtected ? "reward be-locked" : "reward";
        if (longSide) {
          zoneHtml =
            '<span class="lane-zone risk" style="left:0%;width:' + entryPct.toFixed(2) + '%"></span>' +
            '<span class="lane-zone ' + gCls + '" style="left:' + entryPct.toFixed(2) + '%;width:' + (100 - entryPct).toFixed(2) + '%"></span>';
        } else {
          zoneHtml =
            '<span class="lane-zone ' + gCls + '" style="left:0%;width:' + entryPct.toFixed(2) + '%"></span>' +
            '<span class="lane-zone risk" style="left:' + entryPct.toFixed(2) + '%;width:' + (100 - entryPct).toFixed(2) + '%"></span>';
        }
        if (slProtected && slPct > 0.5 && slPct < 99.5) {
          beDot = '<span class="lane-dot be" style="left:' + slPct.toFixed(2) + '%" title="' + esc("Protected BE SL " + fmt(sl, 2)) + '"></span>';
        } else if (!slProtected) {
          slCapDot = '<span class="lane-dot sl-cap" style="left:' + (longSide ? "0%" : "100%") + '" title="' + esc("SL " + fmt(sl, 2)) + '"></span>';
        }
      }
      var curExtra = (state === "open" && slProtected && tone === "ok") ? " be-locked" : "";
      var entryCls = (state === "pending" && otype === "limit") ? "lane-dot entry limit-diamond" : "lane-dot entry";
      var leftScaleHtml = longSide
        ? '<span class="lane-lbl sl">' + esc(slLblTxt) + '</span>'
        : '<span class="lane-lbl tp">' + esc(tpLblTxt) + '</span>';
      var rightScaleHtml = longSide
        ? '<span class="lane-lbl tp">' + esc(tpLblTxt) + '</span>'
        : '<span class="lane-lbl sl">' + esc(slLblTxt) + '</span>';
      return '<div class="live-lane ' + state + (slProtected ? ' oneshot-done' : '') + '" role="group" aria-label="' + esc(aria) + '" title="' + esc(aria) + '">' + head +
        '<div class="lane-row lane-precision">' +
          '<div class="lane"><div class="lane-track">' + zoneHtml + '</div>' + seg +
            slCapDot + beDot + osDot +
            (entryOn ? '<span class="' + entryCls + '" style="left:' + entryPct.toFixed(2) + '%" title="' + esc((state === "pending" ? "Planned entry " : "Entry ") + fmt(entry, 2)) + '"></span>' : '') +
            (hasMark ? '<span class="lane-dot cur ' + tone + curExtra + '" style="left:' + markPct.toFixed(2) + '%" title="' + esc("Mark " + fmt(mark, 2)) + '"></span>' : '') +
          '</div>' +
          (g.hasRange
            ? '<div class="lane-scale">' +
                leftScaleHtml +
                '<span class="lane-lbl ' + midCls + '">' + esc(midLbl) + '</span>' +
                rightScaleHtml +
              '</div>'
            : '') +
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

      var eqRawNum = isPaperOnly ? a.paper_equity_usdt : a.live_equity_usdt;
      var eqFlash = eqRawNum == null ? "" : tickFlashClass("hero:equity", Math.round(Number(eqRawNum) * 100) / 100);
      var cards = [
        '<div class="stat acc-hero"><span class="label">' + esc(eqLabel) + '</span><span class="value mono acc-val-lg' + eqFlash + '">' + esc(eqMain) + '</span><span class="acc-sub">' + esc(eqSub) + '</span></div>',
        '<div class="stat"><span class="label">Engines</span><span class="value mono acc-val"><span class="acc-dot' + (runN > 0 ? ' on' : '') + '"></span>' + esc(runN + " / " + enabledN) + '</span><span class="acc-sub">' + esc(engSub) + '</span></div>',
        '<div class="stat"><span class="label">Positions</span><span class="value mono acc-val">' + esc(posMain) + '</span>' + posSubHtml + '</div>',
        '<div class="stat"><span class="label">Risk Exposure</span><span class="value mono acc-val">$' + esc(fmt(openRisk, 2)) + '</span><span class="acc-sub">' + esc(riskSub) + '</span></div>'
      ];
      document.getElementById("live-account").innerHTML = '<div class="live-account-grid">' + cards.join("") + '</div>';
    }
    function holdChecks(s) {
      var d = s && s.last_decision; if (!d || d.action !== "hold" || !(d.checks || []).length) return "";
      return strategyChecks(d.checks);
    }
    function renderSection(sym, session) {
      var s = session || {}; var running = !!s.running; var stopping = !!s.stopping; var st = getState(sym);
      var smode = (running || stopping || s.pending || s.position) ? (s.mode === "paper" ? "paper" : "live") : liveMode;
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
      var recheckBtn = ' <button type="button" class="btn sm" style="margin-left:8px" data-live-action="recheck" data-symbol="' + esc(sym) + '" title="Re-probe Binance to unlock if closed manually">Re-check exchange</button>';
      if (blk && blk !== "open") alertHtml += '<div class="notice bad" role="alert" style="margin:8px 0"><b>Trading blocked: ' + esc(blk) + '</b> — ' + esc(blkText) + '</div>';
      if (!running && !stopping && pos) alertHtml += '<div class="notice bad" role="alert" style="margin:8px 0"><b>Loop stopped — ' + (isPaper ? 'paper position still open' : 'position still open') + '</b> ' + esc(pos.side) + ' ' + esc(fmt(pos.qty, 4)) + ' @ ' + esc(fmt(pos.entry, 2)) + '. ' + (isPaper ? 'Paper ledger still holds it; this loop is not managing it.' : 'SL/TP/OCO remain on exchange; this loop is not managing it.' + recheckBtn) + '</div>';
      if (!running && !stopping && s.pending) alertHtml += '<div class="notice bad" role="alert" style="margin:8px 0"><b>Loop stopped — pending order still unresolved</b> <span class="mono">' + esc(s.pending) + '</span>. ' + (isPaper ? 'Paper ledger still holds it; this loop is not managing it.' : 'Check Binance / reconcile before starting again.' + recheckBtn) + '</div>';
      if (s.last_error) alertHtml += '<div class="notice warn" role="alert" style="margin:8px 0"><b>last_error</b> ' + esc(s.last_error) + '</div>';
      if (s.equity_error && (!s.last_error || String(s.last_error).indexOf(String(s.equity_error)) < 0)) alertHtml += '<div class="notice warn" role="alert" style="margin:8px 0"><b>equity_error</b> ' + esc(s.equity_error) + '</div>';
      var eqLabel = isPaper ? "Paper equity (USDT) · fixed" : "Realtime equity (USDT) · read-only";
      var eqAttrs = "";
      var eqReadonly = " readonly";
      var eqHelp = isPaper ? 'Default 1000 · risk base = cap if set, else 1000.' : ('as of ' + esc(eqTs) + ' · Start / each cycle' + (s.equity_error ? ' · <span style="color:#e07a7a">' + esc(s.equity_error) + '</span>' : ''));
      var pipeHtml = stratPipeHtml(s);
      var cfgOpen = configDrawerOpen[sym] !== undefined
        ? (!!configDrawerOpen[sym] || !!riskErr || !!capErr)
        : ((!running && !stopping) || !!riskErr || !!capErr);
      var cfgSummary = 'Risk ' + (st.risk === "" ? "1.0" : st.risk) + '% · Cap ' + (st.cap ? "$" + st.cap : "equity") + (hasLiveSnap && s.equity_usdt != null ? ' · Eq $' + eqVal : '');
      var logsHref = '/logs?symbol=' + encodeURIComponent(sym);
      var logsTitle = 'View ' + sym + ' logs' + (s.run_id ? ' (' + s.run_id + ')' : '');
      var runMetaHtml = '<div class="live-config-foot"><a class="live-logs-link" href="' + logsHref + '" title="' + esc(logsTitle) + '">logs ↗</a></div>';
      var toggleLocked = !!(running || stopping || s.pending || s.position);
      var toggleTitle = toggleLocked
        ? "Stop loop and resolve open/pending orders before disabling"
        : "Disable symbol (collapses in place, skipped by Start All & hidden from Overview)";
      var toggleHtml = '<button type="button" role="switch" aria-checked="true" class="sym-toggle on" data-live-toggle="' + esc(sym) + '"' + (toggleLocked ? ' disabled' : '') + ' title="' + esc(toggleTitle) + '"><span class="sym-toggle-track"><span class="sym-toggle-thumb"></span></span></button>';
      var settleCls = justToggledSym === sym ? " just-toggled" : "";
      var curTick = Number(s.current_tick_seconds || s.tick_seconds || 15);
      var hbPill = running
        ? '<span class="live-hb-pill mono' + (curTick < 15 ? ' is-fast' : '') + '" title="Adaptive execution heartbeat (' + (curTick < 15 ? 'active pending/open fast cadence' : 'idle flat cadence') + ')">' + Math.round(curTick) + 's</span>'
        : '';
      var html = '<section id="sym-' + esc(sym) + '" class="card live-symbol-card mode-' + esc(smode) + settleCls + '" data-live-section="' + esc(sym) + '">' +
        '<div class="live-symbol-head"><h3 class="mono">' + esc(sym) + '</h3>' + modePill(smode) + badgeState + hbPill +
          '<span class="spacer"></span>' + toggleHtml +
          '<button type="button" class="btn ' + (isPaper ? 'primary' : 'live-go') + ' sm" data-live-action="start" data-symbol="' + esc(sym) + '"' + startDisabled + ' title="' + esc(startTitle) + '">' + esc(startLabel) + '</button>' +
          '<button type="button" class="btn danger sm" data-live-action="stop" data-symbol="' + esc(sym) + '"' + stopDisabled + '>' + esc(stopLabel) + '</button></div>' +
        pipeHtml + pipelineTraceHtml(s) +
        alertHtml + positionLane(s) + holdChecks(s) +
        '<details class="live-config-drawer" data-live-config="' + esc(sym) + '"' + (cfgOpen ? ' open' : '') + '>' +
          '<summary class="live-config-summary"><span>⚙ Config</span><span class="mono muted">' + esc(cfgSummary) + '</span></summary>' +
          '<div class="live-fields">' +
            '<div class="field tight"><label class="lbl" for="live-risk-' + esc(sym) + '">Risk %</label><input class="input" id="live-risk-' + esc(sym) + '" data-live-input="risk" data-symbol="' + esc(sym) + '" type="text" value="' + esc(st.risk) + '" placeholder="1.0" inputmode="decimal" autocomplete="off" title="One decimal place, >0 and <=100. Blank = 1% default."' + disabled + '><div class="live-risk-error" data-live-risk-error="' + esc(sym) + '">' + esc(riskErr) + '</div></div>' +
            '<div class="field tight"><label class="lbl" for="live-cap-' + esc(sym) + '">Cap USDT <button type="button" class="info-tip" data-tip="Optional: blank = no cap (risk base = equity). Enter e.g. 500 to cap both risk base and max notional.">?</button></label><input class="input" id="live-cap-' + esc(sym) + '" data-live-input="cap" data-symbol="' + esc(sym) + '" type="text" value="' + esc(st.cap) + '" placeholder="blank = equity" inputmode="decimal" autocomplete="off"' + disabled + '><div class="live-risk-error" data-live-cap-error="' + esc(sym) + '">' + esc(capErr) + '</div></div>' +
          '</div>' +
          runMetaHtml +
        '</details>' +
      '</section>';
      return html;
    }
    function renderDisabledSection(sym) {
      var st = getState(sym);
      var cfgHint = 'Risk ' + (st.risk === "" ? "1.0" : st.risk) + '% · Cap ' + (st.cap ? "$" + st.cap : "equity");
      var settleCls = justToggledSym === sym ? " just-toggled" : "";
      return '<section id="sym-' + esc(sym) + '" class="card live-symbol-card is-disabled' + settleCls + '" data-live-section="' + esc(sym) + '">' +
        '<div class="live-symbol-head" style="margin-bottom:0">' +
          '<h3 class="mono">' + esc(sym) + '</h3>' + badgeText("DISABLED", "neutral") +
          '<span class="small muted">' + esc(cfgHint) + ' · skipped by Start All</span>' +
          '<span class="spacer"></span>' +
          '<button type="button" role="switch" aria-checked="false" class="sym-toggle" data-live-toggle="' + esc(sym) + '" title="Enable ' + esc(sym) + ' for Live &amp; Overview"><span class="sym-toggle-track"><span class="sym-toggle-thumb"></span></span></button>' +
        '</div>' +
      '</section>';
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
    function fmtMacroCountdown() {
      var tf = window.__liveTimeframe || {};
      var label = String(tf.macro || "1h");
      var barMs = Number(tf.macro_ms || 3600000);
      if (!(barMs > 0)) barMs = 3600000;
      var remSec = Math.max(0, Math.floor((barMs - (Date.now() % barMs)) / 1000));
      var txt;
      if (remSec >= 3600) {
        var hh = Math.floor(remSec / 3600);
        var rm = Math.floor((remSec % 3600) / 60);
        txt = hh + "h " + (rm < 10 ? "0" : "") + rm + "m";
      } else {
        var mm = Math.floor(remSec / 60);
        var ss = remSec % 60;
        txt = (mm < 10 ? "0" : "") + mm + ":" + (ss < 10 ? "0" : "") + ss;
      }
      return "Next " + label + " · " + txt;
    }
    var loadSeq = 0;
    async function load(opts) {
      var seq = ++loadSeq;
      var d = await api("/api/live");
      if (seq !== loadSeq) return;
      liveAvailable = !!d.available; accountData = d.account || {};
      var _liveRun = Object.keys(d.live_sessions || {}).some(function (k) { var x = d.live_sessions[k] || {}; return x.running || x.stopping || x.pending || x.position; });
      var _paperRun = Object.keys(d.paper_sessions || {}).some(function (k) { var x = d.paper_sessions[k] || {}; return x.running || x.stopping || x.pending || x.position; });
      if (_liveRun && !_paperRun) liveMode = "live";
      else if (_paperRun && !_liveRun) liveMode = "paper";
      renderModeBar(d);
      document.getElementById("v2-banner").innerHTML = "";
      var sessions = d.sessions || {}; symbolList = d.symbols || []; window.__liveSessions = sessions; window.__liveTimeframe = d.timeframe || null;
      var upd = document.getElementById("live-updated"); if (upd) { upd.innerHTML = '<span class="live-hb-dot ping"></span><span id="live-macro-cd" class="live-macro-cd mono">' + esc(fmtMacroCountdown()) + '</span> · refreshed ' + esc(new Date().toLocaleTimeString()); upd.title = "Countdown to next macro bar close (from active timeframe profile) + client-side /api/live refresh freshness (auto-refreshes every 15s while visible)."; }
      presetsDoc = d.presets || {active_preset: "default", preset_names: ["default"], symbols: {}};
      var presetSyms = (presetsDoc && presetsDoc.symbols) || {};
      symbolList.forEach(function (sym) {
        var st = getState(sym);
        var x = sessions[sym];
        if (presetSyms[sym]) {
          var pr = presetSyms[sym];
          st.enabled = pr.enabled !== false;
          if (!dirty[sym]) {
            if (!presetsHydrated) {
              if (pr.risk_pct != null) st.risk = String(pr.risk_pct);
              if (pr.cap_usdt != null) st.cap = String(pr.cap_usdt);
              if (pr.strategy_mode) st.strategy = String(pr.strategy_mode);
            }
          }
        }
        if (x && (x.running || x.stopping)) {
          if (x.risk_pct_override != null) st.risk = String(x.risk_pct_override);
          if (x.cap_usdt != null) st.cap = String(x.cap_usdt);
          if (x.mode === "paper" && x.equity_usdt != null) st.equity = String(x.equity_usdt);
          if (x.strategy_mode) st.strategy = String(x.strategy_mode);
        }
      });
      presetsHydrated = true;
      var visible = {}; Object.keys(sessions).forEach(function (k) { var x = sessions[k] || {}; if (x.running || x.stopping || x.pending || x.position || (x.mode || "live") === liveMode) visible[k] = x; });
      renderBatchBar(sessions);
      var secEl = document.getElementById("live-sections");
      var ae = document.activeElement;
      var skipDom = !!(opts && opts.fromPoll && ae && /^(INPUT|SELECT|TEXTAREA)$/.test(ae.tagName) && (!secEl || !secEl.contains || secEl.contains(ae)));
      if (!skipDom) {
        var secHtml = symbolList.map(function (sym) {
          return isSymbolEnabled(sym, visible[sym])
            ? renderSection(sym, visible[sym])
            : renderDisabledSection(sym);
        }).join("");
        secEl.innerHTML = secHtml || '<div class="card"><div class="empty">No symbols.</div></div>';
      }
      justToggledSym = null;
      renderAccount();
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
      if (saveBtn) saveBtn.onclick = function () { savePresets((presetsDoc && presetsDoc.active_preset) || "default"); };
      if (startAllBtn) startAllBtn.onclick = startAllSymbols;
      if (stopAllBtn) stopAllBtn.onclick = stopAllSymbols;
    }
    function buildOverrides(targets) {
      var list = Array.isArray(targets) ? targets : symbolList;
      var ov = {};
      for (var i = 0; i < list.length; i++) {
        var sym = list[i];
        var st = getState(sym);
        if (!Array.isArray(targets) && st.enabled === false && (riskErrorFor(sym) || capErrorFor(sym))) {
          var p0 = (presetsDoc && presetsDoc.symbols && presetsDoc.symbols[sym]) || {};
          st.risk = p0.risk_pct != null ? String(p0.risk_pct) : "1.0";
          st.cap = p0.cap_usdt != null ? String(p0.cap_usdt) : "";
        }
        var err = riskErrorFor(sym) || capErrorFor(sym);
        if (err) throw new Error(sym + ": " + err);
        var rStr = String(st.risk || "").trim();
        var cStr = String(st.cap || "").trim();
        ov[sym] = {
          risk_pct: rStr === "" ? 1.0 : Number(rStr),
          cap_usdt: cStr === "" ? null : Number(cStr),
          strategy_mode: "llm",
          enabled: st.enabled !== false,
        };
      }
      return ov;
    }
    async function toggleSymbolEnabled(sym, btnEl) {
      var sessions = window.__liveSessions || {};
      var cur = sessions[sym] || {};
      var currentlyEnabled = isSymbolEnabled(sym, cur);
      if (currentlyEnabled && (cur.running || cur.stopping || cur.pending || cur.position)) {
        alert("Stop loop and resolve open/pending orders before disabling " + sym + ".");
        return;
      }
      if (btnEl) {
        if (btnEl.disabled) return;
        btnEl.disabled = true;
        if (btnEl.classList) btnEl.classList.add("is-busy");
      }
      var nextEnabled = !currentlyEnabled;
      var stSym = getState(sym);
      stSym.enabled = nextEnabled;
      if (!nextEnabled && (riskErrorFor(sym) || capErrorFor(sym))) {
        var saved0 = (presetsDoc && presetsDoc.symbols && presetsDoc.symbols[sym]) || {};
        stSym.risk = saved0.risk_pct != null ? String(saved0.risk_pct) : "1.0";
        stSym.cap = saved0.cap_usdt != null ? String(saved0.cap_usdt) : "";
        delete dirty[sym];
      }
      try {
        var entry = {};
        entry[sym] = {enabled: nextEnabled};
        var activePreset = (presetsDoc && presetsDoc.active_preset) || "default";
        presetsDoc = await api("/api/live/presets", {
          method: "POST",
          headers: {"Content-Type": "application/json", Accept: "application/json"},
          body: JSON.stringify({name: activePreset, symbols: entry}),
        });
        justToggledSym = sym;
        await load();
        var msg = document.getElementById("live-batch-msg");
        if (msg) msg.textContent = sym + (nextEnabled ? " enabled" : " disabled");
      } catch (e) {
        if (btnEl) {
          btnEl.disabled = false;
          if (btnEl.classList) btnEl.classList.remove("is-busy");
        }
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
      try { ov = buildOverrides(targets); } catch (e) { alert("Fix inputs first: " + e.message); return; }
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
      var st = getState(sym);
      var rStr = String(st.risk || "").trim();
      var cStr = String(st.cap || "").trim();
      var risk = rStr === "" ? 1.0 : Number(rStr);
      var cap = cStr === "" ? null : Number(cStr);
      var strat = "llm";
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
    async function recheckSymbol(sym, btnEl) {
      if (btnEl) { btnEl.disabled = true; btnEl.textContent = "Checking…"; }
      try {
        var res = await api("/api/live/recheck?symbol=" + encodeURIComponent(sym), {method: "POST"});
        await load();
        if (res && res.still_unresolved) {
          alert(sym + ": position or pending order is still open on Binance.");
        }
      } catch (e) {
        if (btnEl) { btnEl.disabled = false; btnEl.textContent = "Re-check exchange"; }
        alert("Re-check " + sym + " failed: " + e.message);
      }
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
      if (tog) { toggleSymbolEnabled(tog.getAttribute("data-live-toggle"), tog); return; }
      var b = ev.target.closest ? ev.target.closest("[data-live-action]") : null; if (!b) return;
      var sym = b.getAttribute("data-symbol"); var act = b.getAttribute("data-live-action");
      if (act === "start") startSymbol(sym);
      else if (act === "stop") stopSymbol(sym);
      else if (act === "recheck") recheckSymbol(sym, b);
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
    });
    sectionsEl.addEventListener("change", function (ev) {
      var t = ev.target; var kind = t.getAttribute ? t.getAttribute("data-live-input") : null; if (!kind) return;
      var sym = t.getAttribute("data-symbol"); getState(sym)[kind] = t.value;
      if (kind === "strategy") load();
    });
    try { await load(); } catch (e) { document.getElementById("v2-banner").innerHTML = '<div class="notice bad">Load failed: ' + esc(e.message) + ' — retrying…</div>'; }
    function focusHashSymbol() {
      var h = String(location.hash || "");
      if (h.indexOf("#sym-") !== 0) return;
      var el = document.getElementById(decodeURIComponent(h.slice(1)));
      if (!el) return;
      try { el.scrollIntoView({behavior: "smooth", block: "center"}); } catch (e) { el.scrollIntoView(); }
      el.classList.remove("is-focused");
      void el.offsetWidth;
      el.classList.add("is-focused");
    }
    focusHashSymbol();
    window.addEventListener("hashchange", focusHashSymbol);
    async function pollLive() {
      if (document.hidden || livePollInFlight) return;
      var a = document.activeElement; if (a && /^(INPUT|SELECT|TEXTAREA)$/.test(a.tagName)) return; // don't wipe while editing risk/cap
      livePollInFlight = true;
      try { await load({fromPoll: true}); } catch (e) { var u = document.getElementById("live-updated"); if (u) u.textContent = "update failed: " + e.message; }
      finally { livePollInFlight = false; }
    }
    window.__livePoll = setInterval(pollLive, 15000);
    window.__liveMacroCd = setInterval(function () {
      if (document.hidden) return;
      var el = document.getElementById("live-macro-cd");
      if (el) el.textContent = fmtMacroCountdown();
    }, 1000);
  }


  window.BSDashPages = window.BSDashPages || {};
  window.BSDashPages.live = initLive;
})();
