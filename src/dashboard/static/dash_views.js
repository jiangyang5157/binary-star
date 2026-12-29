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
    var inFlight = false, hydrated = false, refreshTimer = null, cdTimer = null;
    var scope = "all";
    try {
      var saved = sessionStorage.getItem("bs_ov_scope");
      if (saved === "session" || saved === "7d" || saved === "all") scope = saved;
    } catch (e) { /* ignore */ }
    var lastLive = null, lastPerf = null;
    var prevEq = null, prevUnreal = null;
    var hoveredSym = null;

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

    function flashEl(el, up) {
      if (!el) return;
      el.classList.remove("tick-up", "tick-down");
      void el.offsetWidth;
      el.classList.add(up ? "tick-up" : "tick-down");
    }

    function pingHeartbeat() {
      var dot = document.getElementById("ov-hb-dot");
      if (!dot) return;
      dot.classList.remove("ping");
      void dot.offsetWidth;
      dot.classList.add("ping");
    }

    function fmtSignedUsd(v) {
      if (v == null || !isFinite(Number(v))) return "—";
      var n = Number(v);
      return (n >= 0 ? "+$" : "-$") + Math.abs(n).toFixed(2);
    }

    function fmtPrice(v) {
      var n = Number(v);
      if (!isFinite(n) || n <= 0) return "—";
      if (n >= 1000) return n.toLocaleString(undefined, {minimumFractionDigits: 2, maximumFractionDigits: 2});
      if (n >= 10) return n.toFixed(2);
      return n.toFixed(4);
    }

    function nextHourInfo() {
      var now = Date.now();
      var hourMs = 3600000;
      var elapsed = now % hourMs;
      var remMs = hourMs - elapsed;
      var totalSec = Math.max(0, Math.floor(remMs / 1000));
      var mm = Math.floor(totalSec / 60);
      var ss = totalSec % 60;
      var txt = (mm < 10 ? "0" : "") + mm + ":" + (ss < 10 ? "0" : "") + ss;
      return {text: txt, pct: Math.max(0.04, Math.min(1, elapsed / hourMs))};
    }

    function computeModel(live, perf) {
      var sessions = live.sessions || {};
      var allSyms = Object.keys(sessions);
      var runningSyms = allSyms.filter(function (s) {
        var x = sessions[s];
        return !!(x && (x.running || x.stopping));
      });
      var a = live.account || {};
      var liveN = Number(a.live_running || 0);
      var paperN = Number(a.paper_running || 0);
      var isPaperOnly = paperN > 0 && liveN === 0;
      var activeMode = isPaperOnly ? "paper" : "live";

      var minStartTs = Infinity;
      runningSyms.forEach(function (sym) {
        var st = Number((sessions[sym] && sessions[sym].started_ts) || 0);
        if (st > 0 && st < minStartTs) minStartTs = st;
      });
      var cutoffMs = 0;
      if (scope === "7d") cutoffMs = Date.now() - 7 * 86400000;
      else if (scope === "session") cutoffMs = isFinite(minStartTs) ? minStartTs : Date.now();

      var runSet = {};
      runningSyms.forEach(function (s) { runSet[s] = true; });

      var rawTrades = (perf && perf.trades) || [];
      var filteredTrades = rawTrades.filter(function (tr) {
        if (!tr || tr.filled === false) return false;
        if (!runSet[tr.symbol]) return false;
        if (runningSyms.length > 0 && tr.mode && String(tr.mode).toLowerCase() !== activeMode) return false;
        var exitTs = Number(tr.exit_ts || tr.ts || 0);
        if (cutoffMs > 0 && exitTs < cutoffMs) return false;
        return true;
      });

      var bySymPerf = {};
      runningSyms.forEach(function (sym) {
        bySymPerf[sym] = {n: 0, wins: 0, net_usdt: 0, net_r: 0, fee_total: 0};
      });
      var totN = 0, totWins = 0, totNetUsd = 0, totNetR = 0, totFee = 0;
      filteredTrades.forEach(function (tr) {
        var p = bySymPerf[tr.symbol];
        if (!p) return;
        var r = Number(tr.pnl_r || 0);
        var u = Number(tr.net_usdt || 0);
        var f = Number(tr.fee_total || 0);
        p.n += 1;
        if (r > 0) p.wins += 1;
        p.net_usdt += u;
        p.net_r += r;
        p.fee_total += f;
        totN += 1;
        if (r > 0) totWins += 1;
        totNetUsd += u;
        totNetR += r;
        totFee += f;
      });

      var totalUnrealUsd = 0, hasOpenPos = false, anyInFlight = false, anyGateBlocked = false, anyLlmActive = false;
      var latestElapsed = null;
      var hourInfo = nextHourInfo();

      var nodes = runningSyms.map(function (sym) {
        var s = sessions[sym] || {};
        var pos = s.position;
        var pend = s.pending_order;
        var os = s.one_shot || {};
        var tr = s.pipeline_trace || {};
        var sp = bySymPerf[sym] || {n: 0, wins: 0, net_usdt: 0, net_r: 0, fee_total: 0};
        if (tr.in_flight) anyInFlight = true;
        if (tr.elapsed_ms != null) latestElapsed = Number(tr.elapsed_ms);
        if (tr.gate && tr.gate.triggered === false && tr.gate.blocked_reason) anyGateBlocked = true;
        if (tr.llm && tr.llm.raw_action) anyLlmActive = true;

        var mark = Number((pos && pos.mark_price) || s.mark_price || 0);
        var kind = "flat";
        var tone = "info";
        var stroke = "#5da9ff";
        var ringPct = hourInfo.pct;
        var ringLabel = hourInfo.text;
        var headTag = "SCAN";
        var line1 = "";
        var line2 = "";
        var unrealUsd = null, unrealR = null;

        if (pos && Number(pos.entry) > 0) {
          hasOpenPos = true;
          kind = "open";
          var side = String(pos.side || "").toUpperCase();
          var dir = side === "SHORT" ? -1 : 1;
          var entry = Number(pos.entry);
          var qty = Number(pos.qty || 0);
          var origSl = Number(pos.orig_sl || pos.stop_loss || 0);
          var curSl = Number(pos.stop_loss || origSl || 0);
          var tp = Number(pos.take_profit || 0);
          var riskDist = origSl > 0 ? Math.abs(entry - origSl) : 0;
          if (mark > 0 && qty > 0) {
            unrealUsd = dir * (mark - entry) * qty;
            totalUnrealUsd += unrealUsd;
          }
          if (mark > 0 && riskDist > 1e-12) {
            unrealR = (dir * (mark - entry)) / riskDist;
          }
          var totalSpan = (tp > 0 && origSl > 0) ? Math.abs(tp - origSl) : 0;
          if (mark > 0 && totalSpan > 1e-12) {
            ringPct = Math.max(0.08, Math.min(1, (dir * (mark - origSl)) / totalSpan));
          } else {
            ringPct = 0.5;
          }
          if (os.triggered) {
            tone = "teal"; stroke = "#2dd4bf";
            headTag = side + " · 1S BE";
          } else if (unrealR != null && unrealR < 0) {
            tone = "bear"; stroke = "#f87171";
            headTag = side + " OPEN";
          } else {
            tone = "bull"; stroke = "#34d399";
            headTag = side + " OPEN";
          }
          ringLabel = unrealR == null ? side : ((unrealR >= 0 ? "+" : "") + unrealR.toFixed(2) + "R");
          line1 = (unrealUsd == null ? "Mark " + fmtPrice(mark) : "Open PnL " + fmtSignedUsd(unrealUsd)) + " · " + fmtPrice(entry) + (mark > 0 ? " → " + fmtPrice(mark) : "");
          line2 = os.triggered
            ? ("1S 70% LOCKED · BE " + fmtPrice(curSl) + " · TP " + fmtPrice(tp))
            : ("SL " + fmtPrice(curSl) + (os.trigger_price ? " · 1S " + fmtPrice(os.trigger_price) : "") + " · TP " + fmtPrice(tp));
        } else if (pend) {
          kind = "limit";
          tone = "warn"; stroke = "#f59e0b";
          var pSide = String(pend.side || "").toUpperCase();
          var lim = Number(pend.limit_price != null ? pend.limit_price : pend.entry_ref || 0);
          var pctDiff = (mark > 0 && lim > 0) ? (((lim - mark) / mark) * 100) : null;
          ringPct = 0.38;
          ringLabel = "LIMIT";
          headTag = pSide + " LIMIT";
          line1 = "Limit @ " + fmtPrice(lim) + (pctDiff != null ? " (" + (pctDiff >= 0 ? "+" : "") + pctDiff.toFixed(2) + "%)" : "");
          line2 = "SL " + fmtPrice(pend.stop_loss) + " · TP " + fmtPrice(pend.take_profit) + " · Armed";
        } else {
          kind = "flat";
          if (tr.in_flight) {
            tone = "warn"; stroke = "#f59e0b";
            headTag = "RUNNING";
            line1 = "Cycle running · TimesFM → Gate → LLM…";
            line2 = "Evaluating 1h bar signal";
          } else {
            tone = "info"; stroke = "#38bdf8";
            headTag = "FLAT · SCAN";
            if (tr.gate && tr.gate.triggered === false && tr.gate.blocked_reason) {
              line1 = "Gate: " + humanizeCode(tr.gate.blocked_reason);
              var atrPct = tr.gate.metrics && tr.gate.metrics.micro_atr_pct != null ? ("ATR " + Number(tr.gate.metrics.micro_atr_pct).toFixed(0) + "%") : "";
              line2 = (atrPct ? atrPct + " · " : "") + "Skipped LLM (0 token)";
            } else if (tr.llm && tr.llm.raw_action) {
              line1 = "Last LLM: " + String(tr.llm.raw_action).toUpperCase();
              line2 = "Next 1h close in " + hourInfo.text + " · 0 Risk";
            } else {
              line1 = "Monitoring 1h boundary";
              line2 = "Next 1h close in " + hourInfo.text + " · 0 Risk";
            }
          }
        }

        var scopeLbl = scope === "all" ? "All" : (scope === "7d" ? "7D" : "Session");
        var perfLine = sp.n > 0
          ? (scopeLbl + ": " + fmtSignedUsd(sp.net_usdt) + " (" + rowNum(sp.net_r) + "R · " + sp.wins + "/" + sp.n + "W)")
          : (scopeLbl + ": 0 closed trades");

        var entryFrac = 0.35;
        if (pos && Number(pos.entry) > 0 && Number(pos.take_profit) > 0) {
          var _sl = Number(pos.orig_sl || pos.stop_loss || 0);
          var _tp = Number(pos.take_profit);
          var _span = Math.abs(_tp - _sl);
          if (_span > 1e-12) entryFrac = Math.max(0.15, Math.min(0.7, Math.abs(Number(pos.entry) - _sl) / _span));
        }

        return {
          sym: sym, s: s, kind: kind, tone: tone, stroke: stroke,
          inFlight: !!tr.in_flight,
          ringPct: ringPct, entryFrac: entryFrac, ringLabel: ringLabel, headTag: headTag,
          line1: line1, line2: line2, perfLine: perfLine,
          unrealUsd: unrealUsd, unrealR: unrealR, mark: mark,
          perf: sp, pos: pos, pend: pend, os: os, tr: tr
        };
      });

      var openN = Number(a.open_positions || 0);
      var openRisk = Number(a.open_risk_usdt || 0);
      var pendRisk = Number(a.pending_risk_usdt || 0);
      var notional = Number(a.notional_usdt || 0);
      var eqNum = isPaperOnly ? a.paper_equity_usdt : a.live_equity_usdt;
      var totalRisk = openRisk + pendRisk;

      return {
        runningSyms: runningSyms,
        allCount: allSyms.length,
        isPaperOnly: isPaperOnly,
        activeMode: activeMode,
        eqNum: eqNum == null ? null : Number(eqNum),
        totalUnrealUsd: hasOpenPos ? totalUnrealUsd : null,
        openN: openN,
        totalRisk: totalRisk,
        notional: notional,
        totN: totN, totWins: totWins, totNetUsd: totNetUsd, totNetR: totNetR, totFee: totFee,
        minStartTs: isFinite(minStartTs) ? minStartTs : null,
        anyInFlight: anyInFlight, anyGateBlocked: anyGateBlocked, anyLlmActive: anyLlmActive,
        latestElapsed: latestElapsed,
        nodes: nodes,
        hourInfo: hourInfo
      };
    }

    function renderDock(model, sym) {
      var dock = document.getElementById("ov-flow-dock");
      if (!dock) return;
      var scopeLbl = scope === "all" ? "All" : (scope === "7d" ? "7D" : "Session");
      var n = sym ? model.nodes.filter(function (x) { return x.sym === sym; })[0] : null;
      if (n) {
        var extra = "";
        if (n.kind === "open" && n.pos) {
          extra =
            '<span class="ov-dock-kv"><span class="ov-dock-k">Entry</span><span class="ov-dock-v mono">' + esc(fmtPrice(n.pos.entry)) + '</span></span>' +
            '<span class="ov-dock-kv"><span class="ov-dock-k">Mark</span><span class="ov-dock-v mono">' + esc(fmtPrice(n.mark)) + '</span></span>' +
            '<span class="ov-dock-kv"><span class="ov-dock-k">SL</span><span class="ov-dock-v mono bad">' + esc(fmtPrice(n.pos.stop_loss)) + '</span></span>' +
            (n.os && n.os.trigger_price ? '<span class="ov-dock-kv"><span class="ov-dock-k">1S +1R</span><span class="ov-dock-v mono teal">' + esc(fmtPrice(n.os.trigger_price)) + (n.os.triggered ? " ✓" : "") + '</span></span>' : '') +
            '<span class="ov-dock-kv"><span class="ov-dock-k">TP</span><span class="ov-dock-v mono ok">' + esc(fmtPrice(n.pos.take_profit)) + '</span></span>';
        } else if (n.kind === "limit" && n.pend) {
          extra =
            '<span class="ov-dock-kv"><span class="ov-dock-k">Limit</span><span class="ov-dock-v mono warn">' + esc(fmtPrice(n.pend.limit_price || n.pend.entry_ref)) + '</span></span>' +
            '<span class="ov-dock-kv"><span class="ov-dock-k">Mark</span><span class="ov-dock-v mono">' + esc(fmtPrice(n.mark)) + '</span></span>' +
            '<span class="ov-dock-kv"><span class="ov-dock-k">SL / TP</span><span class="ov-dock-v mono">' + esc(fmtPrice(n.pend.stop_loss) + " / " + fmtPrice(n.pend.take_profit)) + '</span></span>';
        } else {
          extra =
            '<span class="ov-dock-kv"><span class="ov-dock-k">Mark</span><span class="ov-dock-v mono">' + esc(fmtPrice(n.mark)) + '</span></span>' +
            '<span class="ov-dock-kv"><span class="ov-dock-k">Status</span><span class="ov-dock-v">' + esc(n.line1) + '</span></span>';
        }
        dock.innerHTML =
          '<div class="ov-dock-main">' +
            '<span class="ov-dock-sym mono">' + esc(n.sym) + '</span>' +
            '<span class="badge ' + (n.tone === "bull" ? "bull" : n.tone === "bear" ? "bear" : n.tone === "teal" ? "teal" : n.tone === "warn" ? "warn" : "neutral") + '">' + esc(n.headTag) + '</span>' +
            extra +
          '</div>' +
          '<div class="ov-dock-kv mono"><span class="ov-dock-k">' + esc(scopeLbl) + '</span><span class="ov-dock-v ' + (n.perf.net_usdt > 0 ? "ok" : n.perf.net_usdt < 0 ? "bad" : "") + '">' + esc(n.perfLine) + '</span></div>';
        return;
      }
      if (!model.nodes.length) {
        dock.innerHTML = '<div class="ov-dock-main"><span class="ov-dock-k">Standby</span><span>No live engines running. Go to <a href="/live">Live</a> to start enabled symbols.</span></div>';
        return;
      }
      var sinceTxt = (scope === "session" && model.minStartTs) ? (" · since " + new Date(model.minStartTs).toLocaleTimeString([], {hour: "2-digit", minute: "2-digit"})) : "";
      dock.innerHTML =
        '<div class="ov-dock-main">' +
          '<span class="ov-dock-k">Hover any symbol node to inspect live levels · Click to manage in Live</span>' +
        '</div>' +
        '<div class="ov-dock-kv mono">' +
          '<span class="ov-dock-k">' + esc(scopeLbl + " (" + model.runningSyms.length + " running" + sinceTxt + ")") + '</span>' +
          '<span class="ov-dock-v ' + (model.totNetUsd > 0 ? "ok" : model.totNetUsd < 0 ? "bad" : "") + '">' +
            esc(model.totN > 0 ? (fmtSignedUsd(model.totNetUsd) + " · " + rowNum(model.totNetR) + "R · Fee $" + model.totFee.toFixed(2)) : "0 closed trades") +
          '</span>' +
        '</div>';
    }

    function renderRibbon(model) {
      var el = document.getElementById("ov-ribbon");
      if (!el) return;
      var runN = model.runningSyms.length;
      var eqStr = model.eqNum == null ? "—" : ("$" + fmt(model.eqNum, 2));
      var unrealHtml = "";
      if (model.totalUnrealUsd != null) {
        var uTone = model.totalUnrealUsd >= 0 ? " ok" : " bad";
        unrealHtml = '<span id="ov-rib-unreal" class="ov-unreal-pill mono' + uTone + '">Open PnL ' + esc(fmtSignedUsd(model.totalUnrealUsd)) + '</span>';
      }
      var netTone = model.totN === 0 ? "" : (model.totNetUsd >= 0 ? " ok" : " bad");
      var netMain = model.totN > 0 ? fmtSignedUsd(model.totNetUsd) : "$0.00";
      var netMeta = model.totN > 0
        ? (rowNum(model.totNetR) + "R · " + model.totN + " closed · " + Math.round((model.totWins / model.totN) * 100) + "% win")
        : "No closed trades";
      var scopeLbl = scope === "all" ? "All" : (scope === "7d" ? "7D" : "Session");
      var riskPct = (model.eqNum && model.eqNum > 0 && model.totalRisk > 0) ? ((model.totalRisk / model.eqNum) * 100).toFixed(2) + "%" : "0.00%";
      var levTxt = (model.eqNum && model.eqNum > 0 && model.notional > 0) ? (" · " + (model.notional / model.eqNum).toFixed(2) + "x") : "";
      var riskMain = "$" + fmt(model.totalRisk, 2);
      var riskMeta = riskPct + " · " + model.openN + " open" + levTxt;
      var notionalTip = model.notional > 0 ? ("Notional $" + fmt(model.notional, 0)) : "No active notional";

      el.innerHTML =
        '<div class="ov-ribbon-inner">' +
          '<div class="ov-ribbon-metrics">' +
            '<div class="ov-rib-item">' +
              '<span class="ov-rib-lbl"><span class="acc-dot' + (runN > 0 ? " on" : "") + '"></span>' + esc((model.isPaperOnly ? "Paper" : "Live") + " Equity · " + runN + " Running") + '</span>' +
              '<div class="ov-rib-val-row"><span id="ov-rib-eq" class="ov-rib-eq mono">' + esc(eqStr) + '</span>' + unrealHtml + '</div>' +
            '</div>' +
            '<div class="ov-rib-div"></div>' +
            '<div class="ov-rib-item">' +
              '<span class="ov-rib-lbl">Running Net (' + esc(scopeLbl) + ')</span>' +
              '<div class="ov-rib-val-row"><span class="ov-rib-val mono' + netTone + '">' + esc(netMain) + '</span><span class="ov-rib-sub mono">' + esc(netMeta) + '</span></div>' +
            '</div>' +
            '<div class="ov-rib-div"></div>' +
            '<div class="ov-rib-item" title="' + esc(notionalTip) + '">' +
              '<span class="ov-rib-lbl">Active Risk</span>' +
              '<div class="ov-rib-val-row"><span class="ov-rib-val mono">' + esc(riskMain) + '</span><span class="ov-rib-sub mono">' + esc(riskMeta) + '</span></div>' +
            '</div>' +
          '</div>' +
          '<div class="ov-ribbon-controls">' +
            '<div class="ov-scope-pills" role="group" aria-label="Running performance scope">' +
              '<button type="button" class="ov-scope-btn' + (scope === "session" ? " active" : "") + '" data-scope="session">Session</button>' +
              '<button type="button" class="ov-scope-btn' + (scope === "7d" ? " active" : "") + '" data-scope="7d">7D</button>' +
              '<button type="button" class="ov-scope-btn' + (scope === "all" ? " active" : "") + '" data-scope="all">All</button>' +
            '</div>' +
          '</div>' +
        '</div>';

      el.querySelectorAll(".ov-scope-btn").forEach(function (btn) {
        btn.onclick = function () {
          var next = btn.getAttribute("data-scope");
          if (next && next !== scope) {
            scope = next;
            try { sessionStorage.setItem("bs_ov_scope", scope); } catch (e) { /* ignore */ }
            renderAll(false);
          }
        };
      });

      if (prevEq != null && model.eqNum != null && Math.abs(model.eqNum - prevEq) >= 0.005) {
        flashEl(document.getElementById("ov-rib-eq"), model.eqNum > prevEq);
      }
      if (prevUnreal != null && model.totalUnrealUsd != null && Math.abs(model.totalUnrealUsd - prevUnreal) >= 0.005) {
        flashEl(document.getElementById("ov-rib-unreal"), model.totalUnrealUsd > prevUnreal);
      }
      prevEq = model.eqNum;
      prevUnreal = model.totalUnrealUsd;
    }

    function chamferPath(x, y, w, h, c) {
      return "M " + (x + c) + " " + y +
        " L " + (x + w - c) + " " + y +
        " L " + (x + w) + " " + (y + c) +
        " L " + (x + w) + " " + (y + h - c) +
        " L " + (x + w - c) + " " + (y + h) +
        " L " + (x + c) + " " + (y + h) +
        " L " + x + " " + (y + h - c) +
        " L " + x + " " + (y + c) + " Z";
    }

    function buildDesktopSvg(model) {
      var nodes = model.nodes;
      var count = nodes.length;
      if (count === 0) {
        return '<svg class="ov-flow-svg" viewBox="0 0 980 240" role="img" aria-label="Live Neural Flow Standby">' +
          '<defs><radialGradient id="nf-idle-core"><stop offset="0%" stop-color="#38bdf8" stop-opacity="0.22"/><stop offset="100%" stop-color="#38bdf8" stop-opacity="0"/></radialGradient></defs>' +
          '<g opacity="0.6">' +
            '<path d="' + chamferPath(20, 92, 102, 56, 9) + '" fill="rgba(7,13,24,0.92)" stroke="#2c415e" stroke-width="1.3"/>' +
            '<text x="71" y="116" text-anchor="middle" font-size="11.5" font-weight="700" fill="#8ea4c2">15M/1H FEED</text>' +
            '<text x="71" y="134" text-anchor="middle" font-size="10.5" fill="#5e7491" class="mono">STANDBY</text>' +
            '<line x1="122" y1="120" x2="156" y2="120" stroke="#2c415e" stroke-width="1.5" stroke-dasharray="4 5"/>' +
            '<path d="' + chamferPath(156, 92, 104, 56, 9) + '" fill="rgba(7,13,24,0.92)" stroke="#2c415e" stroke-width="1.3"/>' +
            '<text x="208" y="116" text-anchor="middle" font-size="11.5" font-weight="700" fill="#8ea4c2">TIMESFM 2.5</text>' +
            '<text x="208" y="134" text-anchor="middle" font-size="10.5" fill="#5e7491" class="mono">IDLE</text>' +
            '<line x1="260" y1="120" x2="294" y2="120" stroke="#2c415e" stroke-width="1.5" stroke-dasharray="4 5"/>' +
            '<path d="' + chamferPath(294, 92, 92, 56, 9) + '" fill="rgba(7,13,24,0.92)" stroke="#2c415e" stroke-width="1.3"/>' +
            '<text x="340" y="116" text-anchor="middle" font-size="11.5" font-weight="700" fill="#8ea4c2">GATE</text>' +
            '<text x="340" y="134" text-anchor="middle" font-size="10.5" fill="#5e7491" class="mono">IDLE</text>' +
            '<line x1="386" y1="120" x2="430" y2="120" stroke="#2c415e" stroke-width="1.5" stroke-dasharray="4 5"/>' +
            '<circle cx="484" cy="120" r="64" fill="url(#nf-idle-core)"/>' +
            '<circle cx="484" cy="120" r="50" fill="rgba(7,13,24,0.94)" stroke="#334c6e" stroke-width="1.4" stroke-dasharray="14 6"/>' +
            '<text x="484" y="116" text-anchor="middle" font-size="12.5" font-weight="700" fill="#b7c8df">GEMINI CORE</text>' +
            '<text x="484" y="134" text-anchor="middle" font-size="10.5" fill="#5e7491" class="mono">ALL STOPPED</text>' +
          '</g>' +
          '<path d="M 538 120 C 594 120, 594 120, 646 120" fill="none" stroke="#2c415e" stroke-width="1.5" stroke-dasharray="4 6"/>' +
          '<a href="/live"><path d="' + chamferPath(646, 76, 314, 88, 12) + '" fill="rgba(7,13,24,0.9)" stroke="#38bdf8" stroke-opacity="0.45" stroke-dasharray="6 5" stroke-width="1.4"/>' +
          '<text x="803" y="114" text-anchor="middle" font-size="13.5" font-weight="700" fill="#e8f3ff">SYSTEM STANDBY · 0 RUNNING</text>' +
          '<text x="803" y="137" text-anchor="middle" font-size="12" fill="#38bdf8">Open /live to engage engines →</text></a>' +
        '</svg>';
      }

      var cardH = 104, gap = 18, padY = 18;
      var svgH = Math.max(276, padY * 2 + count * cardH + (count - 1) * gap);
      var midY = svgH / 2;
      var feedCol = "#34d399";
      var fmCol = "#38bdf8";
      var gateCol = model.anyGateBlocked ? "#f59e0b" : "#34d399";
      var llmCol = model.anyInFlight ? "#f59e0b" : "#38bdf8";
      var spineCls = model.anyInFlight ? "nf-wire nf-wire-fast" : "nf-wire nf-wire-flow";
      var feedSub = model.latestElapsed != null ? (model.latestElapsed + "MS") : "SYNCED";
      var gateSub = model.anyGateBlocked ? "GUARDING" : "OPEN";
      var llmSub = model.anyInFlight ? "INFERENCE" : "FLASH-LITE";
      var coreX = 472;

      var branchesHtml = nodes.map(function (n, idx) {
        var cy = padY + idx * (cardH + gap) + cardH / 2;
        var yTop = cy - cardH / 2;
        var spread = count > 1 ? ((idx / (count - 1)) - 0.5) * 44 : 0;
        var srcX = coreX + 54;
        var srcY = midY + spread * 0.45;
        var podX = 618, podW = 346;
        var pathId = "nf-wire-" + idx;
        var pathD = "M " + srcX.toFixed(1) + " " + srcY.toFixed(1) +
          " C " + (srcX + 46).toFixed(1) + " " + srcY.toFixed(1) + ", " +
          (podX - 52).toFixed(1) + " " + cy.toFixed(1) + ", " +
          podX + " " + cy.toFixed(1);
        var wireCls = n.inFlight ? "nf-wire nf-wire-fast" : "nf-wire nf-wire-flow";
        var dur = n.inFlight ? "1.05s" : (n.kind === "open" ? "2.2s" : "3.4s");
        var baseDelay = idx * 0.42;

        // Orbital reticle ring (r=28 -> circ=175.93)
        var dialX = podX + 46;
        var circ = 2 * Math.PI * 28;
        var dash = Math.max(12, Math.round(n.ringPct * circ));
        var isSpin = n.kind === "limit";
        var ringCls = isSpin ? "nf-spin" : "";
        var ringTransform = isSpin ? "" : (' transform="rotate(-90 ' + dialX + ' ' + cy.toFixed(1) + ')"');
        var beaconHtml = (n.kind === "open" || n.inFlight)
          ? '<circle cx="' + dialX + '" cy="' + cy.toFixed(1) + '" r="17" fill="' + n.stroke + '" opacity="0.22" class="nf-beacon"/>'
          : '';
        var cdAttr = n.kind === "flat" ? ' data-cd-ring="' + esc(n.sym) + '"' : '';
        var cdTxtAttr = n.kind === "flat" ? ' data-cd-txt="' + esc(n.sym) + '"' : '';
        var perfColor = n.perf.n === 0 ? "#6e85a3" : (n.perf.net_usdt >= 0 ? "#34d399" : "#f87171");

        // Inline micro-telemetry graphic inside each pod (Price Rail for OPEN, Radar wave for FLAT, Target rail for LIMIT)
        var railX = podX + 86, railW = 242, railY = yTop + 56;
        var visualHtml = "";
        if (n.kind === "open") {
          var entX = railX + Math.round(n.entryFrac * railW);
          var curX = railX + Math.max(6, Math.min(railW - 6, Math.round(n.ringPct * railW)));
          visualHtml =
            '<g>' +
              '<rect x="' + railX + '" y="' + (railY - 2) + '" width="' + (entX - railX) + '" height="4" rx="2" fill="#f87171" opacity="0.32"/>' +
              '<rect x="' + entX + '" y="' + (railY - 2) + '" width="' + (railX + railW - entX) + '" height="4" rx="2" fill="' + (n.tone === "teal" ? "#2dd4bf" : "#34d399") + '" opacity="0.32"/>' +
              '<line x1="' + entX + '" y1="' + (railY - 5) + '" x2="' + entX + '" y2="' + (railY + 5) + '" stroke="#cbd5e1" stroke-width="1.3" opacity="0.7"/>' +
              '<line x1="' + entX + '" y1="' + railY + '" x2="' + curX + '" y2="' + railY + '" stroke="' + n.stroke + '" stroke-width="3" stroke-linecap="round"/>' +
              '<circle cx="' + curX + '" cy="' + railY + '" r="4.5" fill="' + n.stroke + '" filter="url(#nf-glow)"/>' +
              '<circle cx="' + curX + '" cy="' + railY + '" r="2" fill="#ffffff"/>' +
            '</g>';
        } else if (n.kind === "limit") {
          var limX = railX + Math.round(railW * 0.44);
          visualHtml =
            '<g>' +
              '<line x1="' + railX + '" y1="' + railY + '" x2="' + (railX + railW) + '" y2="' + railY + '" stroke="#f59e0b" stroke-opacity="0.35" stroke-width="2" stroke-dasharray="4 4"/>' +
              '<polygon points="' + limX + ',' + (railY - 5) + ' ' + (limX + 5) + ',' + railY + ' ' + limX + ',' + (railY + 5) + ' ' + (limX - 5) + ',' + railY + '" fill="#f59e0b" filter="url(#nf-glow)"/>' +
            '</g>';
        } else {
          // Live sonar waveform for FLAT scanning
          var wy = railY;
          visualHtml =
            '<path d="M ' + railX + ' ' + wy +
              ' L ' + (railX + 36) + ' ' + wy +
              ' L ' + (railX + 46) + ' ' + (wy - 5) +
              ' L ' + (railX + 56) + ' ' + (wy + 5) +
              ' L ' + (railX + 66) + ' ' + wy +
              ' L ' + (railX + 128) + ' ' + wy +
              ' L ' + (railX + 138) + ' ' + (wy - 6) +
              ' L ' + (railX + 148) + ' ' + (wy + 4) +
              ' L ' + (railX + 158) + ' ' + wy +
              ' L ' + (railX + railW) + ' ' + wy +
            '" fill="none" stroke="' + n.stroke + '" stroke-width="1.4" stroke-opacity="0.65" class="nf-wave"/>';
        }

        // Comet-tail 3-photon stream along the Bezier wire
        var cometHtml =
          '<circle r="' + (n.inFlight ? "4" : "3.1") + '" fill="#ffffff" filter="url(#nf-glow)">' +
            '<animateMotion dur="' + dur + '" repeatCount="indefinite" begin="' + baseDelay.toFixed(2) + 's"><mpath href="#' + pathId + '"/></animateMotion>' +
          '</circle>' +
          '<circle r="' + (n.inFlight ? "3" : "2.3") + '" fill="' + n.stroke + '" opacity="0.85">' +
            '<animateMotion dur="' + dur + '" repeatCount="indefinite" begin="' + (baseDelay + 0.055).toFixed(3) + 's"><mpath href="#' + pathId + '"/></animateMotion>' +
          '</circle>' +
          '<circle r="1.6" fill="' + n.stroke + '" opacity="0.45">' +
            '<animateMotion dur="' + dur + '" repeatCount="indefinite" begin="' + (baseDelay + 0.11).toFixed(3) + 's"><mpath href="#' + pathId + '"/></animateMotion>' +
          '</circle>';

        return '<g class="nf-branch' + (hoveredSym === n.sym ? " is-active" : "") + '" data-sym="' + esc(n.sym) + '">' +
          /* Dual-layer energy conduit: soft neon aura + crisp animated core */
          '<path d="' + pathD + '" stroke="' + n.stroke + '" stroke-width="8" class="nf-wire-aura"/>' +
          '<path id="' + pathId + '" d="' + pathD + '" stroke="' + n.stroke + '" stroke-width="' + (n.kind === "open" || n.inFlight ? "2.1" : "1.6") + '" opacity="' + (n.kind === "flat" && !n.inFlight ? "0.78" : "0.96") + '" class="' + wireCls + '"/>' +
          cometHtml +
          '<a href="/live#sym-' + encodeURIComponent(n.sym) + '">' +
            /* Chamfered sci-fi HUD Pod */
            '<path class="nf-pod-shell" d="' + chamferPath(podX, yTop, podW, cardH, 11) + '" fill="url(#nf-pod-bg)" stroke="' + n.stroke + '" stroke-opacity="' + (n.kind === "flat" ? "0.42" : "0.75") + '" stroke-width="1.35"/>' +
            /* Glowing left laser rail + port socket */
            '<line x1="' + (podX + 1.5) + '" y1="' + (yTop + 16) + '" x2="' + (podX + 1.5) + '" y2="' + (yTop + cardH - 16) + '" stroke="' + n.stroke + '" stroke-width="3" stroke-linecap="round" filter="url(#nf-glow)"/>' +
            '<circle cx="' + podX + '" cy="' + cy.toFixed(1) + '" r="3.5" fill="' + n.stroke + '" filter="url(#nf-glow)"/>' +
            /* Top-right HUD corner accent */
            '<path d="M ' + (podX + podW - 22) + ' ' + (yTop + 5) + ' L ' + (podX + podW - 10) + ' ' + (yTop + 5) + ' L ' + (podX + podW - 5) + ' ' + (yTop + 10) + '" fill="none" stroke="' + n.stroke + '" stroke-width="1.2" opacity="0.7"/>' +
            /* Multi-ring Jarvis orbital dial */
            '<circle cx="' + dialX + '" cy="' + cy.toFixed(1) + '" r="33" fill="none" stroke="' + n.stroke + '" stroke-opacity="0.24" stroke-width="1" stroke-dasharray="2 5" class="nf-spin-slow"/>' +
            '<circle cx="' + dialX + '" cy="' + cy.toFixed(1) + '" r="28" fill="rgba(5,10,18,0.8)" stroke="rgba(56,82,114,0.55)" stroke-width="3.6"/>' +
            '<circle cx="' + dialX + '" cy="' + cy.toFixed(1) + '" r="28" fill="none" stroke="' + n.stroke + '" stroke-width="3.8" stroke-dasharray="' + dash + ' ' + Math.round(circ) + '" stroke-linecap="round" filter="url(#nf-glow)" class="' + ringCls + '"' + ringTransform + cdAttr + '/>' +
            beaconHtml +
            '<text x="' + dialX + '" y="' + (cy + 4).toFixed(1) + '" text-anchor="middle" font-size="11.5" font-weight="700" fill="' + n.stroke + '" class="mono"' + cdTxtAttr + '>' + esc(n.ringLabel) + '</text>' +
            /* Pod telemetry text */
            '<text x="' + railX + '" y="' + (yTop + 25).toFixed(1) + '" font-size="14" font-weight="700" letter-spacing="0.03em" fill="#f1f7ff" class="mono">' + esc(n.sym) + '</text>' +
            '<text x="' + (podX + podW - 16) + '" y="' + (yTop + 25).toFixed(1) + '" text-anchor="end" font-size="11" font-weight="700" letter-spacing="0.05em" fill="' + n.stroke + '" class="mono">' + esc(n.headTag) + '</text>' +
            '<text x="' + railX + '" y="' + (yTop + 43).toFixed(1) + '" font-size="11.5" fill="#bfd0e6" class="mono">' + esc(n.line1.slice(0, 36)) + '</text>' +
            visualHtml +
            '<text x="' + railX + '" y="' + (yTop + 76).toFixed(1) + '" font-size="10.5" fill="#7c93b2" class="mono">' + esc(n.line2.slice(0, 42)) + '</text>' +
            '<text x="' + railX + '" y="' + (yTop + 93).toFixed(1) + '" font-size="10.5" font-weight="600" fill="' + perfColor + '" class="mono">' + esc(n.perfLine) + '</text>' +
          '</a>' +
        '</g>';
      }).join("");

      return '<svg id="ov-flow-svg" class="ov-flow-svg' + (hoveredSym ? " is-hovering" : "") + '" viewBox="0 0 980 ' + svgH + '" role="img" aria-label="BinaryStar Live Neural Flow">' +
        '<defs>' +
          '<filter id="nf-glow" x="-45%" y="-45%" width="190%" height="190%">' +
            '<feGaussianBlur stdDeviation="3.2" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>' +
          '</filter>' +
          '<radialGradient id="nf-core-halo" cx="50%" cy="50%" r="50%">' +
            '<stop offset="0%" stop-color="' + llmCol + '" stop-opacity="0.32"/>' +
            '<stop offset="55%" stop-color="' + llmCol + '" stop-opacity="0.08"/>' +
            '<stop offset="100%" stop-color="' + llmCol + '" stop-opacity="0"/>' +
          '</radialGradient>' +
          '<linearGradient id="nf-pod-bg" x1="0" y1="0" x2="1" y2="1">' +
            '<stop offset="0%" stop-color="rgba(13, 22, 36, 0.96)"/>' +
            '<stop offset="100%" stop-color="rgba(7, 12, 21, 0.95)"/>' +
          '</linearGradient>' +
        '</defs>' +

        /* Engine Backbone: Feed -> TimesFM -> Gate -> Gemini Neural Reactor */
        '<g>' +
          /* Spine dual-layer energy lines */
          '<line x1="112" y1="' + midY.toFixed(1) + '" x2="146" y2="' + midY.toFixed(1) + '" stroke="' + fmCol + '" stroke-width="6" class="nf-wire-aura"/>' +
          '<line id="nf-sp-1" x1="112" y1="' + midY.toFixed(1) + '" x2="146" y2="' + midY.toFixed(1) + '" stroke="' + fmCol + '" stroke-width="1.8" class="' + spineCls + '"/>' +
          '<line x1="248" y1="' + midY.toFixed(1) + '" x2="282" y2="' + midY.toFixed(1) + '" stroke="' + gateCol + '" stroke-width="6" class="nf-wire-aura"/>' +
          '<line id="nf-sp-2" x1="248" y1="' + midY.toFixed(1) + '" x2="282" y2="' + midY.toFixed(1) + '" stroke="' + gateCol + '" stroke-width="1.8" class="' + spineCls + '"/>' +
          '<line x1="374" y1="' + midY.toFixed(1) + '" x2="' + (coreX - 56) + '" y2="' + midY.toFixed(1) + '" stroke="' + llmCol + '" stroke-width="6" class="nf-wire-aura"/>' +
          '<line id="nf-sp-3" x1="374" y1="' + midY.toFixed(1) + '" x2="' + (coreX - 56) + '" y2="' + midY.toFixed(1) + '" stroke="' + llmCol + '" stroke-width="1.8" class="' + spineCls + '"/>' +

          /* Stage 1: Feed with live pulse waveform */
          '<path d="' + chamferPath(14, midY - 34, 98, 68, 9) + '" fill="url(#nf-pod-bg)" stroke="' + feedCol + '" stroke-opacity="0.58" stroke-width="1.3"/>' +
          '<text x="63" y="' + (midY - 12).toFixed(1) + '" text-anchor="middle" font-size="11" font-weight="700" letter-spacing="0.06em" fill="#eaf3ff">15M/1H FEED</text>' +
          '<path d="M 28 ' + (midY + 4).toFixed(1) + ' L 42 ' + (midY + 4).toFixed(1) + ' L 48 ' + (midY - 4).toFixed(1) + ' L 54 ' + (midY + 9).toFixed(1) + ' L 61 ' + (midY - 6).toFixed(1) + ' L 68 ' + (midY + 4).toFixed(1) + ' L 98 ' + (midY + 4).toFixed(1) + '" fill="none" stroke="' + feedCol + '" stroke-width="1.5" class="nf-wave"/>' +
          '<text x="63" y="' + (midY + 24).toFixed(1) + '" text-anchor="middle" font-size="10.5" fill="' + feedCol + '" class="mono">' + esc(feedSub) + '</text>' +

          /* Stage 2: TimesFM 2.5 with quantile fan icon */
          '<path d="' + chamferPath(146, midY - 34, 102, 68, 9) + '" fill="url(#nf-pod-bg)" stroke="' + fmCol + '" stroke-opacity="0.55" stroke-width="1.3"/>' +
          '<text x="197" y="' + (midY - 12).toFixed(1) + '" text-anchor="middle" font-size="11" font-weight="700" letter-spacing="0.05em" fill="#eaf3ff">TIMESFM 2.5</text>' +
          '<path d="M 164 ' + (midY + 7).toFixed(1) + ' Q 194 ' + (midY - 7).toFixed(1) + ' 230 ' + (midY - 6).toFixed(1) + ' L 230 ' + (midY + 12).toFixed(1) + ' Q 194 ' + (midY + 8).toFixed(1) + ' 164 ' + (midY + 7).toFixed(1) + ' Z" fill="#38bdf8" opacity="0.22"/>' +
          '<path d="M 164 ' + (midY + 7).toFixed(1) + ' Q 194 ' + (midY + 1).toFixed(1) + ' 230 ' + (midY + 2).toFixed(1) + '" fill="none" stroke="#7dd3fc" stroke-width="1.5"/>' +
          '<text x="197" y="' + (midY + 24).toFixed(1) + '" text-anchor="middle" font-size="10.5" fill="#7dd3fc" class="mono">P10–P90</text>' +

          /* Stage 3: Regime Gate */
          '<path d="' + chamferPath(282, midY - 34, 92, 68, 9) + '" fill="url(#nf-pod-bg)" stroke="' + gateCol + '" stroke-opacity="0.62" stroke-width="1.3"/>' +
          '<text x="328" y="' + (midY - 12).toFixed(1) + '" text-anchor="middle" font-size="11" font-weight="700" letter-spacing="0.05em" fill="#eaf3ff">REGIME GATE</text>' +
          '<polygon points="328,' + (midY - 3).toFixed(1) + ' 339,' + (midY + 3).toFixed(1) + ' 339,' + (midY + 12).toFixed(1) + ' 328,' + (midY + 17).toFixed(1) + ' 317,' + (midY + 12).toFixed(1) + ' 317,' + (midY + 3).toFixed(1) + '" fill="' + gateCol + '" fill-opacity="0.16" stroke="' + gateCol + '" stroke-width="1.3" class="nf-breathe"/>' +
          '<text x="328" y="' + (midY + 26).toFixed(1) + '" text-anchor="middle" font-size="10" fill="' + gateCol + '" class="mono">' + esc(gateSub) + '</text>' +

          /* Stage 4: Central Concentric AI Neural Reactor (Gemini LLM + Hard Guard) */
          '<circle cx="' + coreX + '" cy="' + midY.toFixed(1) + '" r="82" fill="url(#nf-core-halo)"/>' +
          '<circle cx="' + coreX + '" cy="' + midY.toFixed(1) + '" r="62" fill="none" stroke="' + llmCol + '" stroke-opacity="0.32" stroke-width="1.2" stroke-dasharray="18 8 4 8" class="nf-spin-slow"/>' +
          '<circle cx="' + coreX + '" cy="' + midY.toFixed(1) + '" r="53" fill="rgba(7,14,26,0.96)" stroke="' + llmCol + '" stroke-opacity="0.72" stroke-width="1.8" stroke-dasharray="26 8 10 8" filter="url(#nf-glow)" class="nf-spin-rev"/>' +
          '<circle cx="' + coreX + '" cy="' + midY.toFixed(1) + '" r="45" fill="rgba(10,20,36,0.95)" stroke="' + llmCol + '" stroke-opacity="0.4" stroke-width="1"/>' +
          '<circle cx="' + coreX + '" cy="' + midY.toFixed(1) + '" r="36" fill="' + llmCol + '" opacity="0.08" class="nf-breathe"/>' +
          '<text x="' + coreX + '" y="' + (midY - 12).toFixed(1) + '" text-anchor="middle" font-size="12.5" font-weight="800" letter-spacing="0.08em" fill="#f4f9ff">GEMINI</text>' +
          '<text x="' + coreX + '" y="' + (midY + 5).toFixed(1) + '" text-anchor="middle" font-size="10.5" font-weight="700" fill="' + llmCol + '" class="mono">' + esc(llmSub) + '</text>' +
          '<text x="' + coreX + '" y="' + (midY + 21).toFixed(1) + '" text-anchor="middle" font-size="9.5" fill="#7c96b8" class="mono">GUARD · OCO</text>' +
          /* Output emission port dot */
          '<circle cx="' + (coreX + 54) + '" cy="' + midY.toFixed(1) + '" r="4" fill="' + llmCol + '" filter="url(#nf-glow)"/>' +
        '</g>' +

        branchesHtml +
      '</svg>';
    }

    function buildMobileFlow(model) {
      if (!model.nodes.length) {
        return '<div class="ov-mflow"><div class="empty">No running symbols. <a href="/live">Open Live →</a></div></div>';
      }
      var circ = 2 * Math.PI * 19; // r=19 -> 119.38
      var cards = model.nodes.map(function (n) {
        var dash = Math.max(8, Math.round(n.ringPct * circ));
        var cdAttr = n.kind === "flat" ? ' data-cd-mring="' + esc(n.sym) + '"' : '';
        var cdTxtAttr = n.kind === "flat" ? ' data-cd-mtxt="' + esc(n.sym) + '"' : '';
        return '<a class="ov-mflow-node tone-' + esc(n.tone) + '" href="/live#sym-' + encodeURIComponent(n.sym) + '">' +
          '<svg viewBox="0 0 48 48" width="48" height="48" style="flex-shrink:0">' +
            '<circle cx="24" cy="24" r="19" fill="none" stroke="rgba(50,68,94,0.65)" stroke-width="3.5"/>' +
            '<circle cx="24" cy="24" r="19" fill="none" stroke="' + n.stroke + '" stroke-width="3.5" stroke-dasharray="' + dash + ' ' + Math.round(circ) + '" stroke-linecap="round" transform="rotate(-90 24 24)"' + cdAttr + '/>' +
            '<text x="24" y="27.5" text-anchor="middle" font-size="9.5" font-weight="700" fill="' + n.stroke + '" class="mono"' + cdTxtAttr + '>' + esc(n.ringLabel) + '</text>' +
          '</svg>' +
          '<div class="ov-mflow-body">' +
            '<div class="ov-mflow-top"><span class="ov-mflow-sym mono">' + esc(n.sym) + '</span><span class="badge ' + (n.tone === "bull" ? "bull" : n.tone === "bear" ? "bear" : n.tone === "teal" ? "teal" : n.tone === "warn" ? "warn" : "neutral") + '">' + esc(n.headTag) + '</span></div>' +
            '<div class="ov-mflow-mid mono">' + esc(n.line1) + '</div>' +
            '<div class="ov-mflow-foot mono">' + esc(n.perfLine) + '</div>' +
          '</div>' +
        '</a>';
      }).join("");

      return '<div class="ov-mflow">' +
        '<div class="ov-mflow-spine">' +
          '<div class="ov-mflow-stage"><b>Feed</b><span class="mono">15m/1h</span></div><span class="ov-mflow-arrow">→</span>' +
          '<div class="ov-mflow-stage"><b>TimesFM</b><span class="mono">P10–90</span></div><span class="ov-mflow-arrow">→</span>' +
          '<div class="ov-mflow-stage"><b>Gate</b><span class="mono">' + (model.anyGateBlocked ? "Guard" : "Open") + '</span></div><span class="ov-mflow-arrow">→</span>' +
          '<div class="ov-mflow-stage"><b>LLM</b><span class="mono">Guard</span></div>' +
        '</div>' +
        '<div class="ov-mflow-drop"></div>' +
        '<div class="ov-mflow-list">' + cards + '</div>' +
      '</div>';
    }

    function renderAll(withPing) {
      if (!lastLive) return;
      var model = computeModel(lastLive, lastPerf || {});
      renderRibbon(model);
      var stage = document.getElementById("ov-flow-stage");
      if (stage) {
        stage.innerHTML = '<div class="ov-flow-desktop">' + buildDesktopSvg(model) + '</div>' + buildMobileFlow(model);
        var svg = document.getElementById("ov-flow-svg");
        if (svg) {
          svg.querySelectorAll(".nf-branch").forEach(function (g) {
            g.addEventListener("mouseenter", function () {
              hoveredSym = g.getAttribute("data-sym");
              svg.classList.add("is-hovering");
              svg.querySelectorAll(".nf-branch").forEach(function (b) {
                b.classList.toggle("is-active", b === g);
              });
              renderDock(model, hoveredSym);
            });
            g.addEventListener("mouseleave", function () {
              hoveredSym = null;
              svg.classList.remove("is-hovering");
              svg.querySelectorAll(".nf-branch").forEach(function (b) { b.classList.remove("is-active"); });
              renderDock(model, null);
            });
          });
        }
      }
      renderDock(model, hoveredSym);
      var hbTxt = document.getElementById("ov-hb-txt");
      if (hbTxt) hbTxt.textContent = "15s live · " + new Date().toLocaleTimeString([], {hour: "2-digit", minute: "2-digit", second: "2-digit"});
      if (withPing) pingHeartbeat();
    }

    function tickCountdowns() {
      if (document.hidden || !lastLive) return;
      var hi = nextHourInfo();
      var dCirc = Math.round(2 * Math.PI * 28);
      var dDash = Math.max(12, Math.round(hi.pct * dCirc));
      var mCirc = Math.round(2 * Math.PI * 19);
      var mDash = Math.max(8, Math.round(hi.pct * mCirc));
      document.querySelectorAll("[data-cd-txt]").forEach(function (el) { el.textContent = hi.text; });
      document.querySelectorAll("[data-cd-ring]").forEach(function (el) { el.setAttribute("stroke-dasharray", dDash + " " + dCirc); });
      document.querySelectorAll("[data-cd-mtxt]").forEach(function (el) { el.textContent = hi.text; });
      document.querySelectorAll("[data-cd-mring]").forEach(function (el) { el.setAttribute("stroke-dasharray", mDash + " " + mCirc); });
    }

    async function load(isAuto) {
      if (inFlight) return;
      if (isAuto && document.hidden) return;
      inFlight = true;
      try {
        var settled = await Promise.allSettled([
          withTimeout(api("/api/live"), 12000),
          withTimeout(api("/api/performance?basis=actual"), 12000)
        ]);
        var liveOk = settled[0].status === "fulfilled";
        if (!liveOk) throw (settled[0].reason || new Error("Live API unavailable"));
        lastLive = settled[0].value;
        if (settled[1].status === "fulfilled") lastPerf = settled[1].value;

        if (settled[1].status === "rejected") {
          banner("v2-banner", "Performance stats temporarily unavailable — showing live topology.", "warn");
        } else if (!lastLive.available) {
          banner("v2-banner", "Binance credentials not configured — Paper Live mode only.", "warn");
        } else {
          document.getElementById("v2-banner").innerHTML = "";
        }
        renderAll(hydrated);
        hydrated = true;
      } catch (e) {
        banner("v2-banner", "Load failed: " + (e && e.message ? e.message : String(e)), "warn");
        if (!hydrated) {
          var rib = document.getElementById("ov-ribbon");
          var st = document.getElementById("ov-flow-stage");
          if (rib) rib.innerHTML = '<div class="empty">Failed to load overview. <button class="btn sm" id="ov-retry" style="margin-left:8px">Retry</button></div>';
          if (st) st.innerHTML = "";
          var btn = document.getElementById("ov-retry");
          if (btn) btn.onclick = function () { load(false); };
        }
      } finally {
        inFlight = false;
      }
    }

    document.addEventListener("visibilitychange", function () {
      if (!document.hidden) load(false);
    });
    await load(false);
    refreshTimer = setInterval(function () { load(true); }, 15000);
    cdTimer = setInterval(tickCountdowns, 1000);
    window.addEventListener("beforeunload", function () {
      if (refreshTimer) clearInterval(refreshTimer);
      if (cdTimer) clearInterval(cdTimer);
    });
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
    var sp = (typeof URLSearchParams === "function") ? new URLSearchParams(location.search || "") : null;
    var qSym = sp ? sp.get("symbol") : null, qKey = sp ? sp.get("key") : null;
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
    var sp = (typeof URLSearchParams === "function") ? new URLSearchParams(location.search || "") : null;
    var qSym = sp ? sp.get("symbol") : null, qKey = sp ? sp.get("key") : null;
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
  window.BSDashPages.overview = initOverview;
  window.BSDashPages.decisions = initDecisions;
  window.BSDashPages.audits = initAudits;
})();
