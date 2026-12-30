/* Dashboard v2 page controller: Overview (Telemetry Ribbon + Live Neural Flow HUD). */
(function () {
  "use strict";
  var C = window.BSDash || {};
  var esc = C.esc, fmt = C.fmt, rowNum = C.rowNum,
      api = C.api, banner = C.banner, humanizeCode = C.humanizeCode;

  async function initOverview() {
    var FX = window.BSOverviewFx || {};
    var starfield = null;
    var inFlight = false, hydrated = false, refreshTimer = null, cdTimer = null;
    var scope = "all";
    try {
      var saved = sessionStorage.getItem("bs_ov_scope");
      if (saved === "session" || saved === "7d" || saved === "all") scope = saved;
    } catch (e) { /* ignore */ }
    var lastLive = null, lastPerf = null, lastPerfAt = 0, lastClosedKey = null;
    var prevEq = null, prevUnreal = null;
    var lastPulseSig = "", lastModel = null;
    var hoveredSym = null;

    function closedCountsKey(live) {
      var sess = (live && live.sessions) || {};
      return Object.keys(sess).sort().map(function (s) {
        var x = sess[s] || {};
        return s + ":" + (x.ledger_total_closed != null ? x.ledger_total_closed : "") + ":" + (x.ledger_closed != null ? x.ledger_closed : "");
      }).join("|");
    }

    function formatLlmCoreLabels(live) {
      var bindings = (live && live.bindings) || {};
      var syms = Object.keys(bindings);
      var strat = null;
      for (var i = 0; i < syms.length; i++) {
        var list = (bindings[syms[i]] && bindings[syms[i]].strategies) || [];
        if (list.length) { strat = list[0]; break; }
      }
      var rawProv = strat && strat.provider ? String(strat.provider).trim() : "";
      var rawModel = strat && strat.model ? String(strat.model).trim() : "";
      var prov = (rawProv || "GEMINI").toUpperCase().slice(0, 12);
      var modelShort = rawModel;
      if (modelShort && rawProv) {
        modelShort = modelShort.replace(new RegExp("^" + rawProv.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "[-_/]?", "i"), "");
      }
      if (modelShort) {
        modelShort = modelShort.replace(/-latest$/i, "").toUpperCase().slice(0, 14);
      }
      return { provider: prov, model: modelShort || "FLASH-LITE" };
    }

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

      var symMode = {};
      runningSyms.forEach(function (sym) {
        symMode[sym] = String((sessions[sym] && sessions[sym].mode) || activeMode).toLowerCase();
      });

      var minStartTs = Infinity;
      runningSyms.forEach(function (sym) {
        if (symMode[sym] !== activeMode) return;
        var st = Number((sessions[sym] && sessions[sym].started_ts) || 0);
        if (st > 0 && st < minStartTs) minStartTs = st;
      });
      var cutoffMs = 0;
      if (scope === "7d") cutoffMs = Date.now() - 7 * 86400000;
      else if (scope === "session") cutoffMs = isFinite(minStartTs) ? minStartTs : Date.now();

      var runSet = {};
      runningSyms.forEach(function (s) { runSet[s] = true; });

      var bySymPerf = {};
      runningSyms.forEach(function (sym) {
        bySymPerf[sym] = {n: 0, wins: 0, net_usdt: 0, net_r: 0, fee_total: 0};
      });
      var totN = 0, totWins = 0, totNetUsd = 0, totNetR = 0, totFee = 0;

      var rawTrades = (perf && perf.trades) || [];
      var scopedTrades = rawTrades.filter(function (tr) {
        if (!tr || tr.filled === false) return false;
        if (!runSet[tr.symbol]) return false;
        var sm = symMode[tr.symbol];
        if (tr.mode && String(tr.mode).toLowerCase() !== sm) return false;
        var exitTs = Number(tr.exit_ts || tr.ts || 0);
        if (cutoffMs > 0 && exitTs < cutoffMs) return false;
        return true;
      }).slice().sort(function (a, b) {
        return Number(a.exit_ts || a.ts || 0) - Number(b.exit_ts || b.ts || 0);
      });

      var symSeries = {}, symCurves = {}, symCumUsd = {};
      runningSyms.forEach(function (sym) {
        symSeries[sym] = [0];
        symCumUsd[sym] = 0;
        symCurves[sym] = [{cumR: 0, cumUsd: 0, sym: sym, reason: "", ts: 0, r: 0, u: 0}];
      });
      var curvePoints = [{cumR: 0, cumUsd: 0, sym: "", reason: "", ts: 0, r: 0, u: 0}];
      var runCumR = 0, runCumUsd = 0;
      scopedTrades.forEach(function (tr) {
        var r = Number(tr.pnl_r || 0);
        var u = Number(tr.net_usdt || 0);
        var ptBase = {
          ts: Number(tr.exit_ts || tr.ts || 0),
          sym: tr.symbol || "",
          side: String(tr.side || "").toUpperCase(),
          reason: String(tr.exit_reason || "").toLowerCase(),
          r: r, u: u
        };
        var arr = symSeries[tr.symbol];
        if (arr) {
          var nextSymR = arr[arr.length - 1] + r;
          arr.push(nextSymR);
          symCumUsd[tr.symbol] = (symCumUsd[tr.symbol] || 0) + u;
          symCurves[tr.symbol].push(Object.assign({}, ptBase, {cumR: nextSymR, cumUsd: symCumUsd[tr.symbol]}));
        }
        if (symMode[tr.symbol] === activeMode) {
          runCumR += r;
          runCumUsd += u;
          curvePoints.push(Object.assign({}, ptBase, {cumR: runCumR, cumUsd: runCumUsd}));
        }
      });

      if (scope === "all" && perf && (perf.by_mode_symbol || perf.by_symbol)) {
        runningSyms.forEach(function (sym) {
          var sm = symMode[sym];
          var srcMap = perf.by_mode_symbol
            ? (perf.by_mode_symbol[sm] || {})
            : (perf.by_symbol || {});
          var rec = srcMap[sym];
          if (!rec) return;
          var nCnt = Number(rec.n || 0);
          var wCnt = rec.wins != null ? Number(rec.wins) : Math.round(Number(rec.win_rate || 0) * nCnt);
          var uVal = Number(rec.net_usdt || 0);
          var rVal = Number(rec.net_r || 0);
          var fVal = Number(rec.fee_total || 0);
          bySymPerf[sym] = {n: nCnt, wins: wCnt, net_usdt: uVal, net_r: rVal, fee_total: fVal};
          if (sm === activeMode) {
            totN += nCnt;
            totWins += wCnt;
            totNetUsd += uVal;
            totNetR += rVal;
            totFee += fVal;
          }
        });
      } else {
        scopedTrades.forEach(function (tr) {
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
          if (symMode[tr.symbol] === activeMode) {
            totN += 1;
            if (r > 0) totWins += 1;
            totNetUsd += u;
            totNetR += r;
            totFee += f;
          }
        });
      }

      var totalUnrealUsd = 0, hasOpenPos = false, anyInFlight = false, anyGateBlocked = false, anyLlmActive = false, anyFastTick = false;
      var minActiveTick = null;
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
        var tickSec = Number(s.current_tick_seconds || s.tick_seconds || 15);
        if (tickSec < 15) {
          anyFastTick = true;
          if (minActiveTick == null || tickSec < minActiveTick) minActiveTick = tickSec;
        }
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
          var sMode = String(s.mode || activeMode).toLowerCase();
          var inActiveMode = (sMode === activeMode);
          if (inActiveMode) hasOpenPos = true;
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
            if (inActiveMode) totalUnrealUsd += unrealUsd;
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
            headTag = side + " · 1S BE · " + Math.round(tickSec) + "S";
          } else if (unrealR != null && unrealR < 0) {
            tone = "bear"; stroke = "#f87171";
            headTag = side + " OPEN · " + Math.round(tickSec) + "S";
          } else {
            tone = "bull"; stroke = "#34d399";
            headTag = side + " OPEN · " + Math.round(tickSec) + "S";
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
          ringLabel = pctDiff != null ? (Math.abs(pctDiff).toFixed(2) + "%") : "LIMIT";
          headTag = pSide + " LIMIT · " + Math.round(tickSec) + "S";
          line1 = "Limit @ " + fmtPrice(lim) + (mark > 0 ? " · Mark " + fmtPrice(mark) : "");
          line2 = "SL " + fmtPrice(pend.stop_loss) + " · TP " + fmtPrice(pend.take_profit) + (FX.fmtExpiryLeft && pend.expires_ts ? " · " + FX.fmtExpiryLeft(pend.expires_ts) : "");
        } else {
          kind = "flat";
          if (tr.in_flight) {
            tone = "warn"; stroke = "#f59e0b";
            headTag = "THINKING";
            line1 = "Cycle running · TimesFM → Gate → LLM…";
            line2 = "Evaluating 1h bar signal";
          } else {
            tone = "info"; stroke = "#38bdf8";
            headTag = "CRUISE · " + Math.round(tickSec) + "S";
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
          inFlight: !!tr.in_flight, tickSec: tickSec,
          ringPct: ringPct, entryFrac: entryFrac, ringLabel: ringLabel, headTag: headTag,
          line1: line1, line2: line2, perfLine: perfLine,
          unrealUsd: unrealUsd, unrealR: unrealR, mark: mark,
          perf: sp, spark: symSeries[sym] || [0], pos: pos, pend: pend, os: os, tr: tr
        };
      });

      var modeSessions = isPaperOnly ? (live.paper_sessions || null) : (live.live_sessions || null);
      var modeVals = [];
      if (modeSessions && Object.keys(modeSessions).length > 0) {
        modeVals = Object.keys(modeSessions).map(function (k) { return modeSessions[k] || {}; });
      } else {
        modeVals = allSyms
          .map(function (k) { return sessions[k] || {}; })
          .filter(function (x) { return String(x.mode || activeMode).toLowerCase() === activeMode; });
      }
      var hasModeRiskFields = modeVals.length > 0;
      var openN = hasModeRiskFields
        ? modeVals.filter(function (x) { return !!x.position; }).length
        : Number(a.open_positions || 0);
      var openRisk = hasModeRiskFields
        ? modeVals.reduce(function (acc, x) { return acc + Number(x.open_risk_usdt || 0); }, 0)
        : Number(a.open_risk_usdt || 0);
      var pendRisk = hasModeRiskFields
        ? modeVals.reduce(function (acc, x) { return acc + Number(x.pending_risk_usdt || 0); }, 0)
        : Number(a.pending_risk_usdt || 0);
      var notional = hasModeRiskFields
        ? modeVals.reduce(function (acc, x) { return acc + Number(x.notional_usdt || 0); }, 0)
        : Number(a.notional_usdt || 0);
      var eqNum = isPaperOnly ? a.paper_equity_usdt : a.live_equity_usdt;
      var totalRisk = openRisk + pendRisk;
      var llmLabels = formatLlmCoreLabels(live);

      return {
        runningSyms: runningSyms,
        allCount: allSyms.length,
        isPaperOnly: isPaperOnly,
        activeMode: activeMode,
        llmProvider: llmLabels.provider,
        llmModel: llmLabels.model,
        eqNum: eqNum == null ? null : Number(eqNum),
        totalUnrealUsd: hasOpenPos ? totalUnrealUsd : null,
        openN: openN,
        totalRisk: totalRisk,
        notional: notional,
        totN: totN, totWins: totWins, totNetUsd: totNetUsd, totNetR: totNetR, totFee: totFee,
        minStartTs: isFinite(minStartTs) ? minStartTs : null,
        anyInFlight: anyInFlight, anyGateBlocked: anyGateBlocked, anyLlmActive: anyLlmActive,
        anyFastTick: anyFastTick, minActiveTick: minActiveTick,
        latestElapsed: latestElapsed,
        nodes: nodes,
        curvePoints: curvePoints,
        symCurves: symCurves,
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
          var slDistD = FX.pctDiff ? FX.pctDiff(n.pos.stop_loss, n.mark) : "";
          var tpDistD = FX.pctDiff ? FX.pctDiff(n.pos.take_profit, n.mark) : "";
          var isBeD = !!(n.os && n.os.triggered);
          extra =
            '<span class="ov-dock-kv"><span class="ov-dock-k">Entry</span><span class="ov-dock-v mono">' + esc(fmtPrice(n.pos.entry)) + '</span></span>' +
            '<span class="ov-dock-kv"><span class="ov-dock-k">Mark</span><span class="ov-dock-v mono">' + esc(fmtPrice(n.mark)) + '</span></span>' +
            '<span class="ov-dock-kv"><span class="ov-dock-k">' + (isBeD ? 'BE' : 'SL') + '</span><span class="ov-dock-v mono ' + (isBeD ? 'teal' : 'bad') + '">' + esc(fmtPrice(n.pos.stop_loss) + (slDistD ? ' (' + slDistD + ')' : '')) + '</span></span>' +
            (n.os && n.os.trigger_price ? '<span class="ov-dock-kv"><span class="ov-dock-k">1S +1R</span><span class="ov-dock-v mono teal">' + esc(fmtPrice(n.os.trigger_price)) + (isBeD ? " ✓" : "") + '</span></span>' : '') +
            '<span class="ov-dock-kv"><span class="ov-dock-k">TP</span><span class="ov-dock-v mono ok">' + esc(fmtPrice(n.pos.take_profit) + (tpDistD ? ' (' + tpDistD + ')' : '')) + '</span></span>' +
            '<span class="ov-dock-kv"><span class="ov-dock-k">Tick</span><span class="ov-dock-v mono teal">' + Math.round(n.tickSec || 5) + 's</span></span>';
        } else if (n.kind === "limit" && n.pend) {
          var limP = n.pend.limit_price != null ? n.pend.limit_price : n.pend.entry_ref;
          var limDistD = FX.pctDiff ? FX.pctDiff(limP, n.mark) : "";
          extra =
            '<span class="ov-dock-kv"><span class="ov-dock-k">Limit</span><span class="ov-dock-v mono warn">' + esc(fmtPrice(limP) + (limDistD ? ' (' + limDistD + ')' : '')) + '</span></span>' +
            '<span class="ov-dock-kv"><span class="ov-dock-k">Mark</span><span class="ov-dock-v mono">' + esc(fmtPrice(n.mark)) + '</span></span>' +
            '<span class="ov-dock-kv"><span class="ov-dock-k">SL / TP</span><span class="ov-dock-v mono">' + esc(fmtPrice(n.pend.stop_loss) + " / " + fmtPrice(n.pend.take_profit)) + '</span></span>' +
            '<span class="ov-dock-kv"><span class="ov-dock-k">Tick</span><span class="ov-dock-v mono warn">' + Math.round(n.tickSec || 5) + 's</span></span>';
        } else {
          extra =
            '<span class="ov-dock-kv"><span class="ov-dock-k">Mark</span><span class="ov-dock-v mono">' + esc(fmtPrice(n.mark)) + '</span></span>' +
            '<span class="ov-dock-kv"><span class="ov-dock-k">Status</span><span class="ov-dock-v">' + esc(n.line1) + '</span></span>' +
            '<span class="ov-dock-kv"><span class="ov-dock-k">Tick</span><span class="ov-dock-v mono">' + Math.round(n.tickSec || 15) + 's</span></span>';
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
      return FX.chamferPath ? FX.chamferPath(x, y, w, h, c) : ("M " + x + " " + y + " h " + w + " v " + h + " h " + (-w) + " Z");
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
            '<text x="208" y="116" text-anchor="middle" font-size="11.5" font-weight="700" fill="#8ea4c2">TIMESFM 3.0</text>' +
            '<text x="208" y="134" text-anchor="middle" font-size="10.5" fill="#5e7491" class="mono">IDLE</text>' +
            '<line x1="260" y1="120" x2="294" y2="120" stroke="#2c415e" stroke-width="1.5" stroke-dasharray="4 5"/>' +
            '<path d="' + chamferPath(294, 92, 92, 56, 9) + '" fill="rgba(7,13,24,0.92)" stroke="#2c415e" stroke-width="1.3"/>' +
            '<text x="340" y="116" text-anchor="middle" font-size="11.5" font-weight="700" fill="#8ea4c2">GATE</text>' +
            '<text x="340" y="134" text-anchor="middle" font-size="10.5" fill="#5e7491" class="mono">IDLE</text>' +
            '<line x1="386" y1="120" x2="430" y2="120" stroke="#2c415e" stroke-width="1.5" stroke-dasharray="4 5"/>' +
            '<circle cx="484" cy="120" r="64" fill="url(#nf-idle-core)"/>' +
            '<circle cx="484" cy="120" r="50" fill="rgba(7,13,24,0.94)" stroke="#334c6e" stroke-width="1.4" stroke-dasharray="14 6"/>' +
            '<text x="484" y="116" text-anchor="middle" font-size="12.5" font-weight="700" fill="#b7c8df">' + esc(model.llmProvider + " CORE") + '</text>' +
            '<text x="484" y="134" text-anchor="middle" font-size="10.5" fill="#5e7491" class="mono">ALL STOPPED</text>' +
          '</g>' +
          '<path d="M 538 120 C 594 120, 594 120, 646 120" fill="none" stroke="#2c415e" stroke-width="1.5" stroke-dasharray="4 6"/>' +
          '<a href="/live"><path d="' + chamferPath(646, 76, 314, 88, 12) + '" fill="rgba(7,13,24,0.9)" stroke="#38bdf8" stroke-opacity="0.45" stroke-dasharray="6 5" stroke-width="1.4"/>' +
          '<text x="803" y="114" text-anchor="middle" font-size="13.5" font-weight="700" fill="#e8f3ff">SYSTEM STANDBY · 0 RUNNING</text>' +
          '<text x="803" y="137" text-anchor="middle" font-size="12" fill="#38bdf8">Open /live to engage engines →</text></a>' +
        '</svg>';
      }

      var cardH = 108, gap = 16, padY = 16;
      var svgH = Math.max(276, padY * 2 + count * cardH + (count - 1) * gap);
      var midY = svgH / 2;
      var feedCol = "#34d399";
      var fmCol = "#38bdf8";
      var gateCol = model.anyGateBlocked ? "#f59e0b" : "#34d399";
      var llmCol = model.anyInFlight ? "#f59e0b" : "#38bdf8";
      var spineCls = model.anyInFlight ? "nf-wire nf-wire-fast" : "nf-wire nf-wire-flow";
      var feedSub = model.latestElapsed != null ? (model.latestElapsed + "MS") : "SYNCED";
      var gateSub = model.anyGateBlocked ? "GUARDING" : "OPEN";
      var llmSub = model.anyInFlight ? "INFERENCE" : model.llmModel;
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
        var isHot = (n.kind === "open" || n.kind === "limit" || n.inFlight);
        var wireCls = (n.inFlight || isHot) ? "nf-wire nf-wire-fast" : "nf-wire nf-wire-flow";
        var dur = n.inFlight ? "0.95s" : (isHot ? "1.45s" : "3.4s");
        var baseDelay = idx * 0.42;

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
        var sparkHtml = buildPodSparkline(n.spark, podX + podW - 72, yTop + 82, 56, 16, idx);

        var railX = podX + 86, railW = 242, railY = yTop + 57;
        var visualHtml = FX.buildPrecisionRail
          ? FX.buildPrecisionRail(n, railX, railY, railW, fmtPrice)
          : "";

        var cometHtml =
          '<circle r="' + (isHot ? "3.6" : "2.8") + '" fill="#ffffff" filter="url(#nf-glow)">' +
            '<animateMotion dur="' + dur + '" repeatCount="indefinite" begin="' + baseDelay.toFixed(2) + 's"><mpath href="#' + pathId + '"/></animateMotion>' +
          '</circle>' +
          '<circle r="' + (isHot ? "2.8" : "2.1") + '" fill="' + n.stroke + '" opacity="0.85">' +
            '<animateMotion dur="' + dur + '" repeatCount="indefinite" begin="' + (baseDelay + 0.055).toFixed(3) + 's"><mpath href="#' + pathId + '"/></animateMotion>' +
          '</circle>' +
          (isHot
            ? '<circle r="2.6" fill="' + n.stroke + '" opacity="0.9" filter="url(#nf-glow)"><animateMotion dur="' + dur + '" repeatCount="indefinite" begin="' + (baseDelay + 0.68).toFixed(2) + 's"><mpath href="#' + pathId + '"/></animateMotion></circle>'
            : '<circle r="1.5" fill="' + n.stroke + '" opacity="0.42"><animateMotion dur="' + dur + '" repeatCount="indefinite" begin="' + (baseDelay + 0.11).toFixed(3) + 's"><mpath href="#' + pathId + '"/></animateMotion></circle>');

        var entryRippleHtml = isHot
          ? '<circle cx="' + podX + '" cy="' + cy.toFixed(1) + '" r="4.2" fill="none" stroke="' + n.stroke + '" stroke-width="1.25" class="nf-ripple"/>'
          : '';

        return '<g class="nf-branch' + (hoveredSym === n.sym ? " is-active" : "") + '" data-sym="' + esc(n.sym) + '">' +
          '<path d="' + pathD + '" stroke="' + n.stroke + '" stroke-width="' + (isHot ? "8" : "5") + '" class="nf-wire-aura"/>' +
          '<path id="' + pathId + '" d="' + pathD + '" stroke="' + n.stroke + '" stroke-width="' + (isHot ? "2.1" : "1.5") + '" opacity="' + (isHot ? "0.96" : "0.72") + '" class="' + wireCls + '"/>' +
          cometHtml + entryRippleHtml +
          '<a href="/live#sym-' + encodeURIComponent(n.sym) + '">' +
            '<path class="nf-pod-shell" d="' + chamferPath(podX, yTop, podW, cardH, 11) + '" fill="url(#nf-pod-bg)" stroke="' + n.stroke + '" stroke-opacity="' + (n.kind === "flat" ? "0.42" : "0.75") + '" stroke-width="1.35"/>' +
            '<line x1="' + (podX + 1.5) + '" y1="' + (yTop + 16) + '" x2="' + (podX + 1.5) + '" y2="' + (yTop + cardH - 16) + '" stroke="' + n.stroke + '" stroke-width="3" stroke-linecap="round" filter="url(#nf-glow)"/>' +
            '<circle cx="' + podX + '" cy="' + cy.toFixed(1) + '" r="3.5" fill="' + n.stroke + '" filter="url(#nf-glow)"/>' +
            '<path d="M ' + (podX + podW - 22) + ' ' + (yTop + 5) + ' L ' + (podX + podW - 10) + ' ' + (yTop + 5) + ' L ' + (podX + podW - 5) + ' ' + (yTop + 10) + '" fill="none" stroke="' + n.stroke + '" stroke-width="1.2" opacity="0.7"/>' +
            '<circle cx="' + dialX + '" cy="' + cy.toFixed(1) + '" r="33" fill="none" stroke="' + n.stroke + '" stroke-opacity="0.24" stroke-width="1" stroke-dasharray="2 5" class="nf-spin-slow"/>' +
            '<circle cx="' + dialX + '" cy="' + cy.toFixed(1) + '" r="28" fill="rgba(5,10,18,0.8)" stroke="rgba(56,82,114,0.55)" stroke-width="3.2"/>' +
            '<circle cx="' + dialX + '" cy="' + cy.toFixed(1) + '" r="28" fill="none" stroke="' + n.stroke + '" stroke-width="3.4" stroke-dasharray="' + dash + ' ' + Math.round(circ) + '" stroke-linecap="round" filter="url(#nf-glow)" class="' + ringCls + '"' + ringTransform + cdAttr + '/>' +
            beaconHtml +
            '<text x="' + dialX + '" y="' + (cy + 4).toFixed(1) + '" text-anchor="middle" font-size="11.5" font-weight="700" fill="' + n.stroke + '" class="mono"' + cdTxtAttr + '>' + esc(n.ringLabel) + '</text>' +
            '<text x="' + railX + '" y="' + (yTop + 23).toFixed(1) + '" font-size="14" font-weight="700" letter-spacing="0.03em" fill="#f1f7ff" class="mono">' + esc(n.sym) + '</text>' +
            '<text x="' + (podX + podW - 16) + '" y="' + (yTop + 23).toFixed(1) + '" text-anchor="end" font-size="10.5" font-weight="700" letter-spacing="0.05em" fill="' + n.stroke + '" class="mono">' + esc(n.headTag) + '</text>' +
            '<text x="' + railX + '" y="' + (yTop + 41).toFixed(1) + '" font-size="11.2" fill="#bfd0e6" class="mono">' + esc(n.line1.slice(0, 36)) + '</text>' +
            visualHtml +
            '<text x="' + railX + '" y="' + (yTop + 96).toFixed(1) + '" font-size="10.5" font-weight="600" fill="' + perfColor + '" class="mono">' + esc(n.perfLine.slice(0, 29)) + '</text>' +
            sparkHtml +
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

        '<g>' +
          '<line x1="112" y1="' + midY.toFixed(1) + '" x2="146" y2="' + midY.toFixed(1) + '" stroke="' + fmCol + '" stroke-width="6" class="nf-wire-aura"/>' +
          '<path id="nf-sp-1" d="M 112 ' + midY.toFixed(1) + ' L 146 ' + midY.toFixed(1) + '" stroke="' + fmCol + '" stroke-width="1.8" class="' + spineCls + '"/>' +
          '<circle r="2.4" fill="#ffffff" filter="url(#nf-glow)"><animateMotion dur="1.3s" repeatCount="indefinite"><mpath href="#nf-sp-1"/></animateMotion></circle>' +
          '<line x1="248" y1="' + midY.toFixed(1) + '" x2="282" y2="' + midY.toFixed(1) + '" stroke="' + gateCol + '" stroke-width="6" class="nf-wire-aura"/>' +
          '<path id="nf-sp-2" d="M 248 ' + midY.toFixed(1) + ' L 282 ' + midY.toFixed(1) + '" stroke="' + gateCol + '" stroke-width="1.8" class="' + spineCls + '"/>' +
          '<circle r="2.4" fill="#ffffff" filter="url(#nf-glow)"><animateMotion dur="1.3s" repeatCount="indefinite" begin="0.42s"><mpath href="#nf-sp-2"/></animateMotion></circle>' +
          '<line x1="374" y1="' + midY.toFixed(1) + '" x2="' + (coreX - 56) + '" y2="' + midY.toFixed(1) + '" stroke="' + llmCol + '" stroke-width="6" class="nf-wire-aura"/>' +
          '<path id="nf-sp-3" d="M 374 ' + midY.toFixed(1) + ' L ' + (coreX - 56) + ' ' + midY.toFixed(1) + '" stroke="' + llmCol + '" stroke-width="1.8" class="' + spineCls + '"/>' +
          '<circle r="2.6" fill="#ffffff" filter="url(#nf-glow)"><animateMotion dur="1.3s" repeatCount="indefinite" begin="0.84s"><mpath href="#nf-sp-3"/></animateMotion></circle>' +

          '<path d="' + chamferPath(14, midY - 34, 98, 68, 9) + '" fill="url(#nf-pod-bg)" stroke="' + feedCol + '" stroke-opacity="0.58" stroke-width="1.3"/>' +
          '<text x="63" y="' + (midY - 12).toFixed(1) + '" text-anchor="middle" font-size="11" font-weight="700" letter-spacing="0.06em" fill="#eaf3ff">15M/1H FEED</text>' +
          '<path d="M 28 ' + (midY + 4).toFixed(1) + ' L 42 ' + (midY + 4).toFixed(1) + ' L 48 ' + (midY - 4).toFixed(1) + ' L 54 ' + (midY + 9).toFixed(1) + ' L 61 ' + (midY - 6).toFixed(1) + ' L 68 ' + (midY + 4).toFixed(1) + ' L 98 ' + (midY + 4).toFixed(1) + '" fill="none" stroke="' + feedCol + '" stroke-width="1.5" class="nf-wave"/>' +
          '<text x="63" y="' + (midY + 24).toFixed(1) + '" text-anchor="middle" font-size="10.5" fill="' + feedCol + '" class="mono">' + esc(feedSub) + '</text>' +

          '<path d="' + chamferPath(146, midY - 34, 102, 68, 9) + '" fill="url(#nf-pod-bg)" stroke="' + fmCol + '" stroke-opacity="0.55" stroke-width="1.3"/>' +
          '<text x="197" y="' + (midY - 12).toFixed(1) + '" text-anchor="middle" font-size="11" font-weight="700" letter-spacing="0.05em" fill="#eaf3ff">TIMESFM 3.0</text>' +
          '<path d="M 164 ' + (midY + 7).toFixed(1) + ' Q 194 ' + (midY - 7).toFixed(1) + ' 230 ' + (midY - 6).toFixed(1) + ' L 230 ' + (midY + 12).toFixed(1) + ' Q 194 ' + (midY + 8).toFixed(1) + ' 164 ' + (midY + 7).toFixed(1) + ' Z" fill="#38bdf8" opacity="0.22"/>' +
          '<path d="M 164 ' + (midY + 7).toFixed(1) + ' Q 194 ' + (midY + 1).toFixed(1) + ' 230 ' + (midY + 2).toFixed(1) + '" fill="none" stroke="#7dd3fc" stroke-width="1.5"/>' +
          '<text x="197" y="' + (midY + 24).toFixed(1) + '" text-anchor="middle" font-size="10.5" fill="#7dd3fc" class="mono">P10–P90</text>' +

          '<path d="' + chamferPath(282, midY - 34, 92, 68, 9) + '" fill="url(#nf-pod-bg)" stroke="' + gateCol + '" stroke-opacity="0.62" stroke-width="1.3"/>' +
          '<text x="328" y="' + (midY - 12).toFixed(1) + '" text-anchor="middle" font-size="11" font-weight="700" letter-spacing="0.05em" fill="#eaf3ff">REGIME GATE</text>' +
          '<polygon points="328,' + (midY - 3).toFixed(1) + ' 339,' + (midY + 3).toFixed(1) + ' 339,' + (midY + 12).toFixed(1) + ' 328,' + (midY + 17).toFixed(1) + ' 317,' + (midY + 12).toFixed(1) + ' 317,' + (midY + 3).toFixed(1) + '" fill="' + gateCol + '" fill-opacity="0.16" stroke="' + gateCol + '" stroke-width="1.3" class="nf-breathe"/>' +
          '<text x="328" y="' + (midY + 26).toFixed(1) + '" text-anchor="middle" font-size="10" fill="' + gateCol + '" class="mono">' + esc(gateSub) + '</text>' +

          '<circle cx="' + coreX + '" cy="' + midY.toFixed(1) + '" r="86" fill="url(#nf-core-halo)"/>' +
          '<circle cx="' + coreX + '" cy="' + midY.toFixed(1) + '" r="69" fill="none" stroke="' + llmCol + '" stroke-opacity="0.22" stroke-width="0.9" stroke-dasharray="22 12 4 12" class="nf-spin-rev"/>' +
          '<circle cx="' + coreX + '" cy="' + midY.toFixed(1) + '" r="62" fill="none" stroke="' + llmCol + '" stroke-opacity="0.34" stroke-width="1.15" stroke-dasharray="18 8 4 8" class="nf-spin-slow"/>' +
          '<circle cx="' + coreX + '" cy="' + midY.toFixed(1) + '" r="53" fill="rgba(7,14,26,0.96)" stroke="' + llmCol + '" stroke-opacity="0.72" stroke-width="1.8" stroke-dasharray="26 8 10 8" filter="url(#nf-glow)" class="nf-spin-rev"/>' +
          '<circle cx="' + coreX + '" cy="' + midY.toFixed(1) + '" r="45" fill="rgba(10,20,36,0.95)" stroke="' + llmCol + '" stroke-opacity="0.4" stroke-width="1"/>' +
          '<circle cx="' + coreX + '" cy="' + midY.toFixed(1) + '" r="36" fill="' + llmCol + '" opacity="0.08" class="nf-breathe"/>' +
          '<text x="' + coreX + '" y="' + (midY - 12).toFixed(1) + '" text-anchor="middle" font-size="12.5" font-weight="800" letter-spacing="0.08em" fill="#f4f9ff">' + esc(model.llmProvider) + '</text>' +
          '<text x="' + coreX + '" y="' + (midY + 5).toFixed(1) + '" text-anchor="middle" font-size="10.5" font-weight="700" fill="' + llmCol + '" class="mono">' + esc(llmSub) + '</text>' +
          '<text x="' + coreX + '" y="' + (midY + 21).toFixed(1) + '" text-anchor="middle" font-size="9.5" fill="#7c96b8" class="mono">GUARD · OCO</text>' +
          '<circle cx="' + (coreX + 54) + '" cy="' + midY.toFixed(1) + '" r="4" fill="' + llmCol + '" filter="url(#nf-glow)"/>' +
        '</g>' +

        branchesHtml +
      '</svg>';
    }

    function buildMobileFlow(model) {
      if (!model.nodes.length) {
        return '<div class="ov-mflow"><div class="empty">No running symbols. <a href="/live">Open Live →</a></div></div>';
      }
      var circ = 2 * Math.PI * 19;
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

    function buildPodSparkline(vals, x, y, w, h, idx) {
      return FX.buildPodSparkline ? FX.buildPodSparkline(vals, x, y, w, h, idx) : "";
    }

    function buildPulseCurveHtml(model, focusSym) {
      var scopeLbl = scope === "all" ? "ALL" : (scope === "7d" ? "7D" : "SESSION");
      var focusNode = focusSym ? model.nodes.filter(function (x) { return x.sym === focusSym; })[0] : null;
      var pts = focusNode ? ((model.symCurves && model.symCurves[focusSym]) || []) : (model.curvePoints || []);
      var nCnt = focusNode ? Number(focusNode.perf.n || 0) : model.totN;
      var netR = focusNode ? Number(focusNode.perf.net_r || 0) : model.totNetR;
      var netUsd = focusNode ? Number(focusNode.perf.net_usdt || 0) : model.totNetUsd;
      var ttlTxt = focusNode ? (focusNode.sym.replace(/USDT$/, "") + " CURVE · " + scopeLbl) : ("RUNNING CURVE · " + scopeLbl);
      var endR = pts.length > 1 ? pts[pts.length - 1].cumR : 0;
      var col = endR >= 0 ? "#34d399" : "#f87171", curveSvg = "";
      if (pts.length <= 1) {
        var emptyTxt = focusNode ? ("No closed trades for " + focusNode.sym + " in " + scopeLbl) : ("Waiting for closed trades in " + scopeLbl);
        curveSvg = '<svg class="ov-curve-svg" viewBox="0 0 520 88" role="img" aria-label="Running Cumulative Curve">' +
          '<line x1="36" y1="44" x2="508" y2="44" stroke="#334155" stroke-width="1" stroke-dasharray="4 4"/>' +
          '<text x="30" y="47" text-anchor="end" font-size="9.5" fill="#64748b" class="mono">0R</text>' +
          '<text x="272" y="38" text-anchor="middle" font-size="11" fill="#64748b" class="mono">' + esc(emptyTxt) + '</text></svg>';
      } else {
        var W = 520, H = 88, L = 38, R = 12, T = 10, B = 12, pW = W - L - R, pH = H - T - B;
        var ys = pts.map(function (p) { return p.cumR; });
        var minY = Math.min(0, Math.min.apply(null, ys)), maxY = Math.max(0, Math.max.apply(null, ys));
        var pad = Math.max(0.25, (maxY - minY) * 0.14); minY -= pad; maxY += pad;
        var yFn = function (v) { return T + pH - ((v - minY) / (maxY - minY)) * pH; };
        var xFn = function (i) { return L + (i / (pts.length - 1)) * pW; };
        var y0 = yFn(0), coords = pts.map(function (p, i) { return xFn(i).toFixed(1) + "," + yFn(p.cumR).toFixed(1); });
        var areaD = "M " + xFn(0).toFixed(1) + " " + y0.toFixed(1) + " L " + coords.join(" L ") + " L " + xFn(pts.length - 1).toFixed(1) + " " + y0.toFixed(1) + " Z";
        var lastPtC = pts[pts.length - 1];
        var lastXc = xFn(pts.length - 1).toFixed(1), lastYc = yFn(lastPtC.cumR).toFixed(1);
        var laserHtml =
          '<line x1="' + lastXc + '" y1="' + T + '" x2="' + lastXc + '" y2="' + (H - B) + '" stroke="' + col + '" stroke-opacity="0.32" stroke-width="1" stroke-dasharray="2 3"/>' +
          '<circle cx="' + lastXc + '" cy="' + lastYc + '" r="7" fill="' + col + '" opacity="0.24" class="nf-beacon"/>';
        var dots = pts.slice(1).map(function (p, idx) {
          var i = idx + 1, isLast = i === pts.length - 1;
          var dc = p.reason === "tp" ? "#34d399" : (p.reason === "be" ? "#2dd4bf" : (p.reason === "sl" ? "#f87171" : "#fbbf24"));
          var tip = p.sym + " " + p.side + " · " + (p.reason || "closed").toUpperCase() + " · " + rowNum(p.r) + "R (" + fmtSignedUsd(p.u) + ") · Cum " + rowNum(p.cumR) + "R";
          return '<circle cx="' + xFn(i).toFixed(1) + '" cy="' + yFn(p.cumR).toFixed(1) + '" r="' + (isLast ? "3.8" : "2.6") + '" fill="' + dc + '"' + (isLast ? ' filter="url(#ov-cglow)"' : '') + '><title>' + esc(tip) + '</title></circle>' +
            (isLast ? '<circle cx="' + xFn(i).toFixed(1) + '" cy="' + yFn(p.cumR).toFixed(1) + '" r="1.4" fill="#ffffff" pointer-events="none"/>' : '');
        }).join("");
        curveSvg = '<svg class="ov-curve-svg" viewBox="0 0 520 88" role="img" aria-label="Running Cumulative Curve"><defs>' +
          '<filter id="ov-cglow" x="-60%" y="-60%" width="220%" height="220%"><feGaussianBlur stdDeviation="2.4" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>' +
          '<linearGradient id="ov-cfill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="' + col + '" stop-opacity="0.28"/><stop offset="100%" stop-color="' + col + '" stop-opacity="0.01"/></linearGradient></defs>' +
          '<line x1="' + L + '" y1="' + y0.toFixed(1) + '" x2="' + (W - R) + '" y2="' + y0.toFixed(1) + '" stroke="#475569" stroke-opacity="0.55" stroke-width="1" stroke-dasharray="3 4"/>' +
          '<text x="' + (L - 5) + '" y="' + (T + 4) + '" text-anchor="end" font-size="9" fill="#64748b" class="mono">' + esc(rowNum(maxY)) + 'R</text>' +
          '<text x="' + (L - 5) + '" y="' + (y0 + 3).toFixed(1) + '" text-anchor="end" font-size="9" fill="#94a3b8" class="mono">0R</text>' +
          '<text x="' + (L - 5) + '" y="' + (H - B + 3) + '" text-anchor="end" font-size="9" fill="#64748b" class="mono">' + esc(rowNum(minY)) + 'R</text>' +
          '<path d="' + areaD + '" fill="url(#ov-cfill)"/><polyline points="' + coords.join(" ") + '" fill="none" stroke="' + col + '" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>' + laserHtml + dots + '</svg>';
      }
      var hdrSummary = nCnt > 0 ? ('<span class="mono ' + (netR >= 0 ? 'ov-pos' : 'ov-neg') + '">' + esc(rowNum(netR) + "R · " + fmtSignedUsd(netUsd)) + '</span>') : '<span class="mono muted">0 closed</span>';
      return '<div class="ov-pulse-head"><span class="ov-pulse-ttl' + (focusNode ? ' is-focus' : '') + '">' + esc(ttlTxt) + '</span>' + hdrSummary + '<a class="live-logs-link" href="/performance">Performance ↗</a></div>' + curveSvg;
    }

    function setFocusSym(sym) {
      hoveredSym = sym || null;
      var svg = document.getElementById("ov-flow-svg");
      if (svg) {
        svg.classList.toggle("is-hovering", !!hoveredSym);
        svg.querySelectorAll(".nf-branch").forEach(function (b) {
          b.classList.toggle("is-active", !!hoveredSym && b.getAttribute("data-sym") === hoveredSym);
        });
      }
      var strip = document.getElementById("ov-pulse-strip");
      if (strip) {
        strip.querySelectorAll(".ov-attr-row").forEach(function (r) {
          r.classList.toggle("is-active", !!hoveredSym && r.getAttribute("data-sym") === hoveredSym);
        });
      }
      if (lastModel) {
        var cp = document.getElementById("ov-curve-panel");
        if (cp) cp.innerHTML = buildPulseCurveHtml(lastModel, hoveredSym);
        renderDock(lastModel, hoveredSym);
      }
    }

    function renderPulseStrip(model) {
      var box = document.getElementById("ov-pulse-strip");
      if (!box) return;
      if (!model.nodes.length) { box.innerHTML = ""; box.hidden = true; lastPulseSig = "empty"; return; }
      box.hidden = false;
      var pts = model.curvePoints || [];
      var sig = scope + "|" + model.activeMode + "|" + model.runningSyms.join(",") + "|" + model.totN + "|" + Number(model.totNetR || 0).toFixed(4) + "|" + pts.length;
      if (sig === lastPulseSig) return;
      lastPulseSig = sig;

      var maxAbsR = Math.max(0.5, Math.max.apply(null, model.nodes.map(function (n) { return Math.abs(Number(n.perf.net_r || 0)); })));
      var barsHtml = model.nodes.map(function (n) {
        var rVal = Number(n.perf.net_r || 0), uVal = Number(n.perf.net_usdt || 0);
        var pct = Math.min(48, Math.round((Math.abs(rVal) / maxAbsR) * 48));
        var posCls = rVal > 1e-6 ? "pos" : (rVal < -1e-6 ? "neg" : "flat");
        var fillStyle = posCls === "pos" ? ('left:50%;width:' + Math.max(3, pct) + '%') : (posCls === "neg" ? ('right:50%;width:' + Math.max(3, pct) + '%') : 'left:calc(50% - 1px);width:2px');
        return '<a class="ov-attr-row' + (hoveredSym === n.sym ? ' is-active' : '') + '" data-sym="' + esc(n.sym) + '" href="/live#sym-' + encodeURIComponent(n.sym) + '">' +
          '<span class="ov-attr-sym mono">' + esc(n.sym.replace(/USDT$/, "")) + '</span>' +
          '<span class="ov-attr-track"><span class="ov-attr-zero"></span><span class="ov-attr-fill ' + posCls + '" style="' + fillStyle + '"></span></span>' +
          '<span class="ov-attr-val mono ' + posCls + '">' + esc(n.perf.n > 0 ? (rowNum(rVal) + "R") : "0.00R") + ' <small>' + esc(n.perf.n > 0 ? fmtSignedUsd(uVal) : "0/0") + '</small></span></a>';
      }).join("");

      box.innerHTML =
        '<div id="ov-curve-panel" class="ov-pulse-panel ov-pulse-curve">' + buildPulseCurveHtml(model, hoveredSym) + '</div>' +
        '<div class="ov-pulse-panel ov-pulse-attr"><div class="ov-pulse-head"><span class="ov-pulse-ttl">ATTRIBUTION · ' + esc(model.nodes.length) + ' RUNNING</span><span class="mono muted">hover to inspect</span></div><div class="ov-attr-list">' + barsHtml + '</div></div>';
      box.querySelectorAll(".ov-attr-row").forEach(function (row) {
        row.addEventListener("mouseenter", function () { setFocusSym(row.getAttribute("data-sym")); });
        row.addEventListener("mouseleave", function () { setFocusSym(null); });
      });
    }

    function renderAll(withPing) {
      if (!lastLive) return;
      var model = computeModel(lastLive, lastPerf || {});
      lastModel = model;
      renderRibbon(model);
      var stage = document.getElementById("ov-flow-stage");
      if (stage) {
        stage.innerHTML = '<div class="ov-flow-desktop">' + buildDesktopSvg(model) + '</div>' + buildMobileFlow(model);
        var svg = document.getElementById("ov-flow-svg");
        if (svg) {
          svg.querySelectorAll(".nf-branch").forEach(function (g) {
            g.addEventListener("mouseenter", function () { setFocusSym(g.getAttribute("data-sym")); });
            g.addEventListener("mouseleave", function () { setFocusSym(null); });
          });
        }
      }
      renderPulseStrip(model);
      renderDock(model, hoveredSym);
      var hbWrap = document.getElementById("ov-hb");
      var hbTxt = document.getElementById("ov-hb-txt");
      var hbDot = document.getElementById("ov-hb-dot");
      var hbMode = model.anyInFlight ? "infer" : (model.anyFastTick ? "active" : "idle");
      if (hbWrap) {
        hbWrap.classList.toggle("is-fast", hbMode === "active");
        hbWrap.classList.toggle("is-infer", hbMode === "infer");
      }
      if (hbDot) {
        hbDot.classList.toggle("is-fast", hbMode === "active");
        hbDot.classList.toggle("is-infer", hbMode === "infer");
      }
      if (hbTxt) {
        var cadLbl = hbMode === "infer"
          ? "LLM inference"
          : (hbMode === "active" ? (Math.round(model.minActiveTick || 5) + "s active") : "15s live");
        hbTxt.textContent = cadLbl + " · " + new Date().toLocaleTimeString([], {hour: "2-digit", minute: "2-digit", second: "2-digit"});
      }
      if (!starfield && FX.createStarfield) {
        starfield = FX.createStarfield(document.getElementById("ov-star-canvas"));
      }
      if (starfield) starfield.setMode(hbMode);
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
        var perfFailed = false;
        if (!lastPerf) {
          var settled = await Promise.allSettled([
            withTimeout(api("/api/live"), 12000),
            withTimeout(api("/api/performance?basis=actual"), 12000)
          ]);
          if (settled[0].status !== "fulfilled") throw (settled[0].reason || new Error("Live API unavailable"));
          lastLive = settled[0].value;
          if (settled[1].status === "fulfilled") {
            lastPerf = settled[1].value;
            lastPerfAt = Date.now();
            lastClosedKey = closedCountsKey(lastLive);
          } else {
            perfFailed = true;
          }
        } else {
          lastLive = await withTimeout(api("/api/live"), 12000);
          var curClosedKey = closedCountsKey(lastLive);
          var perfStale = (Date.now() - lastPerfAt) >= 60000;
          if (curClosedKey !== lastClosedKey || perfStale) {
            try {
              lastPerf = await withTimeout(api("/api/performance?basis=actual"), 12000);
              lastPerfAt = Date.now();
              lastClosedKey = curClosedKey;
            } catch (pe) {
              perfFailed = true;
            }
          }
        }

        var bEl = document.getElementById("v2-banner");
        if (perfFailed) {
          banner("v2-banner", "Performance stats temporarily unavailable — showing live topology.", "warn");
        } else if (!lastLive.available) {
          banner("v2-banner", "Binance credentials not configured — Paper Live mode only.", "warn");
        } else if (bEl) {
          bEl.innerHTML = "";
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
      if (starfield) starfield.destroy();
    });
  }

  window.BSDashPages = window.BSDashPages || {};
  window.BSDashPages.overview = initOverview;
})();
