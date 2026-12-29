/* Dashboard v2 page controllers: Performance, Data & Config. */
(function () {
  "use strict";
  var C = window.BSDash || {};
  var esc = C.esc, fmtTs = C.fmtTs, fmt = C.fmt, fmtFileTs = C.fmtFileTs, rowNum = C.rowNum,
      badge = C.badge, sideBadge = C.sideBadge, actionBadge = C.actionBadge,
      isLlmLive = C.isLlmLive, sourceBadge = C.sourceBadge, outcomeBadge = C.outcomeBadge,
      actualBadge = C.actualBadge, api = C.api, banner = C.banner, bindingsHtml = C.bindingsHtml,
      decisionRows = C.decisionRows, decisionTable = C.decisionTable,
      auditRows = C.auditRows, auditTable = C.auditTable, tableRows = C.tableRows;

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
      var lastX = Xidx(series.length - 1).toFixed(1);
      var zeroY = Y(0).toFixed(1);
      var areaPts = L + "," + zeroY + " " + pts + " " + lastX + "," + zeroY;
      var lineCol = lastVal >= 0 ? "#34d399" : "#d4a348";
      svg.setAttribute("preserveAspectRatio", "xMidYMid meet");
      svg.innerHTML = '<defs><linearGradient id="p2-eq-grad" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="' + lineCol + '" stop-opacity="0.24"/><stop offset="100%" stop-color="' + lineCol + '" stop-opacity="0.01"/></linearGradient></defs>' +
        grid + '<line x1="' + L + '" y1="' + zeroY + '" x2="' + (W - R) + '" y2="' + zeroY + '" stroke="#324258"/>' +
        '<polygon fill="url(#p2-eq-grad)" points="' + areaPts + '"/>' +
        '<polyline fill="none" stroke="' + lineCol + '" stroke-width="2.2" stroke-linejoin="round" points="' + pts + '"/>' + dots +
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
    function isLiveLoopTrade(r) {
      if (!r) return false;
      var tk = String((r.transport && r.transport.kind) || "");
      return tk === "live_loop" || tk.indexOf("live_loop") === 0 || r.release === "llm_live_loop";
    }
    function aggregateFiltered(raw, trades) {
      var filled = (trades || []).filter(function (t) { return t && t.filled !== false; });
      var noFillN = (trades || []).length - filled.length;
      var n = filled.length;
      var netR = 0, grossR = 0, feeR = 0, wins = 0, winR = 0, lossR = 0, worstR = null;
      var tpN = 0, beN = 0, slN = 0, manN = 0, toN = 0, partN = 0;
      var bySym = {}, byOut = {}, bySide = {}, byOt = {};
      function accGroup(map, key, r) {
        if (!map[key]) map[key] = {n: 0, net_r: 0, wins: 0};
        map[key].n += 1; map[key].net_r += r; if (r > 0) map[key].wins += 1;
      }
      function finGroup(map) {
        Object.keys(map).forEach(function (k) { map[k].win_rate = map[k].n ? map[k].wins / map[k].n : null; });
        return map;
      }
      var ordered = filled.slice().sort(function (a, b) { return Number(a.exit_ts || a.ts || 0) - Number(b.exit_ts || b.ts || 0); });
      var cum = 0, peak = 0, maxDd = 0;
      var eq = ordered.map(function (t) {
        var r = Number(t.pnl_r || 0);
        cum += r; if (cum > peak) peak = cum;
        var dd = cum - peak; if (dd < maxDd) maxDd = dd;
        return Object.assign({}, t, {cum_r: cum, dd_r: dd});
      });
      filled.forEach(function (t) {
        var r = Number(t.pnl_r || 0);
        netR += r; grossR += Number(t.gross_r || 0); feeR += Number(t.fee_r || 0);
        if (r > 0) { wins += 1; winR += r; } else if (r < 0) { lossR += Math.abs(r); }
        if (worstR == null || r < worstR) worstR = r;
        var er = String(t.exit_reason || "").toLowerCase();
        if (er === "tp") tpN += 1; else if (er === "be") beN += 1; else if (er === "sl") slN += 1; else if (er === "manual") manN += 1; else if (er === "timeout") toN += 1;
        if (t.partial_done) partN += 1;
        accGroup(bySym, t.symbol || "—", r);
        accGroup(byOut, er || "unknown", r);
        accGroup(bySide, String(t.side || "unknown").toLowerCase(), r);
        accGroup(byOt, String(t.order_type || "unknown").toLowerCase(), r);
      });
      return Object.assign({}, raw, {
        basis_label: "llm audit (live loop only)",
        n: n, no_fill_n: noFillN,
        net_r: n ? netR : 0, gross_r: n ? grossR : 0, fee_r: n ? feeR : 0,
        avg_r: n ? netR / n : null, win_rate: n ? wins / n : null,
        pf: lossR > 0 ? (winR / lossR) : (winR > 0 ? 99 : null),
        worst_r: worstR, max_dd_r: n ? maxDd : 0,
        tp_n: tpN, be_n: beN, sl_n: slN, manual_n: manN, timeout_n: toN,
        partial_n: partN, one_shot_rate: n ? partN / n : null,
        equity: eq, trades: filled,
        by_symbol: finGroup(bySym), by_outcome: finGroup(byOut),
        by_side: finGroup(bySide), by_order_type: finGroup(byOt)
      });
    }
    async function load() {
      var sym = document.getElementById("p2-symbol").value;
      var bas = curBasisRaw.indexOf("actual") === 0 ? "actual" : curBasisRaw;
      var mode = curBasisRaw === "actual_live" ? "live" : curBasisRaw === "actual_paper" ? "paper" : "";
      var metric = (document.getElementById("p2-metric") || {}).value || "r";
      var srWrap = document.getElementById("p2-single-wrap");
      var srBox = document.getElementById("p2-include-single");
      if (srWrap) srWrap.hidden = (bas !== "llm");
      var q = "?basis=" + encodeURIComponent(bas) + (mode ? "&mode=" + mode : "") + (sym ? "&symbol=" + encodeURIComponent(sym) : "") + (curDays ? "&days=" + encodeURIComponent(curDays) : "");
      var d = await api("/api/performance" + q);
      if (bas === "llm" && !(srBox && srBox.checked)) {
        d = aggregateFiltered(d, (d.trades || []).filter(isLiveLoopTrade));
      }
      var bb = document.getElementById("p2-basis-badge");
      if (bb) { bb.textContent = "source: " + (d.basis_label || bas); bb.className = "badge " + (bas === "actual" ? "bull" : bas === "llm" ? "gold" : "warn"); }
      var sel = document.getElementById("p2-symbol");
      if (sel.options.length <= 1) (d.symbols || []).forEach(function (s) { var o = document.createElement("option"); o.value = s; o.textContent = s; sel.appendChild(o); });
      var osRate = d.one_shot_rate == null ? "—" : (d.one_shot_rate * 100).toFixed(1) + "% (" + (d.partial_n || 0) + "/" + (d.n || 0) + ")";
      var nfMeta = d.no_fill_n ? (" · " + d.no_fill_n + " no-fill" + (d.limit_fill_rate != null ? " (" + Math.round(d.limit_fill_rate * 100) + "% fill)" : "")) : "";
      var k = [
        ["Net PnL (USDT)", d.net_usdt == null ? "—" : (d.net_usdt >= 0 ? "+$" : "-$") + fmt(Math.abs(d.net_usdt), 2), (d.n || 0) + " closed" + nfMeta],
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
    var srChk = document.getElementById("p2-include-single");
    if (srChk) srChk.onchange = load;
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


  window.BSDashPages = window.BSDashPages || {};
  window.BSDashPages.performance = initPerformance;
  window.BSDashPages.data = initData;
})();
