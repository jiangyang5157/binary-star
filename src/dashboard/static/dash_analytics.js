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
      var svg = document.getElementById("p2-equity"); var W = 900, H = 260, L = metric === "usdt" ? 68 : 54, R = 16, T = 16, B = 30;
      svg.setAttribute("preserveAspectRatio", "xMidYMid meet");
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
      var hasTs = eq.every(function (p) { return Number(p.exit_ts || 0) > 0; });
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
      var tMin = hasTs ? Math.min.apply(null, order.map(function (g) { return g.t; })) : 0;
      var tMax = hasTs ? Math.max.apply(null, order.map(function (g) { return g.t; })) : order.length;
      var tPad = hasTs ? Math.max(60_000, Math.round((tMax - tMin) * 0.05)) : 0.25;
      var t0 = tMin - tPad;
      var t1 = hasTs && tMax === tMin ? tMax + tPad : tMax;
      function Xidx(i) {
        if (i === 0) return L;
        if (!hasTs) return L + i * (W - L - R) / Math.max(1, order.length);
        return L + (order[i - 1].t - t0) / Math.max(1, t1 - t0) * (W - L - R);
      }
      var mn = Math.min.apply(null, [0].concat(series)); var mx = Math.max.apply(null, [0].concat(series)); var span = (mx - mn) || 1;
      function Y(v) { return T + (mx - v) / span * (H - T - B); }
      var pts = series.map(function (v, i) { return Xidx(i).toFixed(1) + "," + Y(v).toFixed(1); }).join(" ");
      function fmtUsd(v) {
        var n = Number(v);
        if (!isFinite(n)) return "—";
        return (n >= 0 ? "+$" : "-$") + Math.abs(n).toFixed(2);
      }
      function fmtVal(v) {
        if (metric === "usdt") return fmtUsd(v);
        return (v >= 0 ? "+" : "") + v.toFixed(2) + "R";
      }
      function tradeLine(t) {
        return [t.symbol, (t.side || "").toUpperCase(), (t.order_type || "").toUpperCase(), (t.exit_reason || "").toUpperCase() + (t.partial_done ? " [1S]" : ""), rowNum(t.pnl_r) + "R",
          (t.actual ? "ACTUAL " + (t.mode || "") : (t.basis || "audit")),
          t.net_usdt == null ? "" : fmtUsd(t.net_usdt)].filter(function (x) { return x !== ""; }).join(" · ");
      }
      function groupHtml(g, full) {
        var cumVal = metric === "usdt" ? fmtUsd(g.usdt) : rowNum(g.r) + "R";
        var head = fmtTs(g.t) + " · " + g.trades.length + " trade" + (g.trades.length > 1 ? "s" : "");
        var sub = "net " + rowNum(g.pnl_r) + "R" + (metric === "usdt" ? " (" + fmtUsd(g.group_usdt) + ")" : "") + " · cum " + cumVal + (g.dd_r < 0 ? " · DD " + g.dd_r.toFixed(2) + "R" : "");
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
        var aria = fmtTs(g.t) + " · " + g.trades.length + " trade(s) · net " + rowNum(g.pnl_r) + "R · cum " + (metric === "usdt" ? fmtUsd(g.usdt) : rowNum(g.r) + "R");
        return '<circle cx="' + x + '" cy="' + y + '" r="' + (3.2 + Math.min(2, g.trades.length - 1) * 0.7).toFixed(1) + '" fill="' + color + '" stroke="#0b0f16" stroke-width="1" pointer-events="none"/>' +
          '<circle cx="' + x + '" cy="' + y + '" r="11" fill="transparent" data-g="' + i + '" tabindex="0" role="button" aria-label="' + esc(aria) + '" style="cursor:pointer"/>';
      }).join("");
      var firstLabel = hasTs ? new Date(Math.min.apply(null, order.map(function (g) { return g.t; }))).toLocaleDateString(undefined, {month: "short", day: "numeric"}) : "start";
      var lastLabel = hasTs ? new Date(Math.max.apply(null, order.map(function (g) { return g.t; }))).toLocaleDateString(undefined, {month: "short", day: "numeric"}) : "latest";
      var lastVal = series[series.length - 1];
      var lastX = Xidx(series.length - 1).toFixed(1);
      var lastY = Y(lastVal).toFixed(1);
      var zeroY = Y(0).toFixed(1);
      var peakVal = Math.max.apply(null, [0].concat(series));
      var hwmHtml = "";
      if (peakVal > 0.01 && peakVal - lastVal > 0.01) {
        var peakY = Y(peakVal).toFixed(1);
        hwmHtml = '<line x1="' + L + '" y1="' + peakY + '" x2="' + (W - R) + '" y2="' + peakY + '" stroke="#38bdf8" stroke-opacity="0.38" stroke-dasharray="4 4"/>' +
          '<text x="' + (W - R) + '" y="' + (Y(peakVal) - 4).toFixed(1) + '" text-anchor="end" fill="#38bdf8" font-size="9.5" opacity="0.85">HWM ' + esc(fmtVal(peakVal)) + '</text>';
      }
      var areaPts = L + "," + zeroY + " " + pts + " " + lastX + "," + zeroY;
      var lineCol = lastVal >= 0 ? "#34d399" : "#f87171";
      var laserHtml =
        '<line x1="' + lastX + '" y1="' + T + '" x2="' + lastX + '" y2="' + (H - B) + '" stroke="' + lineCol + '" stroke-opacity="0.3" stroke-dasharray="2 3"/>' +
        '<circle cx="' + lastX + '" cy="' + lastY + '" r="8" fill="' + lineCol + '" opacity="0.22" class="nf-beacon" pointer-events="none"/>';
      svg.setAttribute("preserveAspectRatio", "xMidYMid meet");
      svg.innerHTML = '<defs><linearGradient id="p2-eq-grad" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="' + lineCol + '" stop-opacity="0.24"/><stop offset="100%" stop-color="' + lineCol + '" stop-opacity="0.01"/></linearGradient></defs>' +
        grid + '<line x1="' + L + '" y1="' + zeroY + '" x2="' + (W - R) + '" y2="' + zeroY + '" stroke="#324258"/>' + hwmHtml +
        '<polygon fill="url(#p2-eq-grad)" points="' + areaPts + '"/>' +
        '<polyline fill="none" stroke="' + lineCol + '" stroke-width="2.2" stroke-linejoin="round" points="' + pts + '"/>' + laserHtml + dots +
        '<text x="' + L + '" y="' + (H - 8) + '" fill="#7f90a8" font-size="10">' + esc(firstLabel) + '</text>' +
        (order.length > 1 && lastLabel !== firstLabel ? '<text x="' + (W - R) + '" y="' + (H - 8) + '" text-anchor="end" fill="#7f90a8" font-size="10">' + esc(lastLabel) + '</text>' : '') +
        '<text x="' + (W - R) + '" y="' + Math.max(12, Math.min(H - B - 4, Y(lastVal) - 8)).toFixed(1) + '" text-anchor="end" fill="' + (lastVal >= 0 ? "#34d399" : "#f87171") + '" font-size="11" font-weight="700">' + esc(fmtVal(lastVal)) + '</text>';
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
    function renderBySymbol(bySym, activeSym) {
      var keys = Object.keys(bySym || {});
      if (!keys.length) return '<tr><td colspan="5" class="muted">No resolved trades</td></tr>';
      keys.sort(function (a, b) { return Number((bySym[b] || {}).net_r || 0) - Number((bySym[a] || {}).net_r || 0); });
      var maxAbs = Math.max.apply(null, [0.5].concat(keys.map(function (k) { return Math.abs(Number((bySym[k] || {}).net_r || 0)); })));
      return keys.map(function (k) {
        var r = bySym[k] || {};
        var nr = Number(r.net_r || 0);
        var w = Math.min(50, Math.abs(nr) / maxAbs * 50).toFixed(1);
        var fill = '<span class="sym-r-fill ' + (nr >= 0 ? 'pos' : 'neg') + '" style="width:' + w + '%"></span>';
        var isSel = activeSym && activeSym === k;
        return '<tr class="sym-row-click' + (isSel ? ' is-selected' : '') + '" data-p2-sym="' + esc(k) + '" title="Click to filter curve by ' + esc(k) + ' (click again to show all)">' +
          '<td class="mono" data-label="Symbol">' + esc(k) + '</td>' +
          '<td class="num" data-label="n">' + esc(r.n) + '</td>' +
          '<td data-label="Net R"><div class="sym-r-cell"><div class="sym-r-track"><span class="sym-r-mid"></span>' + fill + '</div><span class="mono ' + (nr > 0 ? 'ok' : nr < 0 ? 'bad' : '') + '" style="min-width:56px;text-align:right">' + esc(rowNum(nr)) + '</span></div></td>' +
          '<td class="num mono ' + (r.net_usdt > 0 ? 'ok' : r.net_usdt < 0 ? 'bad' : '') + '" data-label="Net $">' + (r.net_usdt == null ? "—" : (r.net_usdt >= 0 ? "+$" : "-$") + esc(fmt(Math.abs(r.net_usdt), 2))) + '</td>' +
          '<td class="num" data-label="Win">' + (r.win_rate == null ? "—" : (r.win_rate * 100).toFixed(1) + "%") + '</td></tr>';
      }).join("");
    }
    var perfReqId = 0;
    async function load() {
      var myId = ++perfReqId;
      var sym = document.getElementById("p2-symbol").value;
      var bas = curBasisRaw.indexOf("actual") === 0 ? "actual" : curBasisRaw;
      var mode = curBasisRaw === "actual_live" ? "live" : curBasisRaw === "actual_paper" ? "paper" : "";
      var metric = (document.getElementById("p2-metric") || {}).value || "r";
      var srWrap = document.getElementById("p2-single-wrap");
      var srBox = document.getElementById("p2-include-single");
      if (srWrap) srWrap.hidden = (bas !== "llm");
      var includeSingle = !!(srBox && srBox.checked);
      var q = "?basis=" + encodeURIComponent(bas)
        + (mode ? "&mode=" + mode : "")
        + (sym ? "&symbol=" + encodeURIComponent(sym) : "")
        + (curDays ? "&days=" + encodeURIComponent(curDays) : "")
        + (bas === "llm" ? "&include_single=" + (includeSingle ? "true" : "false") : "");
      try {
        var d = await api("/api/performance" + q);
        if (myId !== perfReqId) return;
        var bEl = document.getElementById("v2-banner");
        if (bEl) bEl.innerHTML = "";
        var bb = document.getElementById("p2-basis-badge");
        if (bb) { bb.textContent = d.basis_label || bas; bb.className = "badge " + (bas === "actual" ? "bull" : bas === "llm" ? "gold" : "warn"); }
        var sel = document.getElementById("p2-symbol");
        var existing = {};
        Array.prototype.forEach.call(sel.options, function (o) { existing[o.value] = 1; });
        (d.symbols || []).forEach(function (s) {
          if (!existing[s]) {
            var o = document.createElement("option"); o.value = s; o.textContent = s; sel.appendChild(o);
            existing[s] = 1;
          }
        });
        var osRate = d.one_shot_rate == null ? "—" : (d.one_shot_rate * 100).toFixed(1) + "% (" + (d.partial_n || 0) + "/" + (d.n || 0) + ")";
        var nfMeta = d.no_fill_n ? (" · " + d.no_fill_n + " no-fill" + (d.limit_fill_rate != null ? " (" + Math.round(d.limit_fill_rate * 100) + "% fill)" : "")) : "";
        var netUsdTone = d.net_usdt == null ? "" : (d.net_usdt > 0 ? "ok" : (d.net_usdt < 0 ? "bad" : ""));
        var netRTone = d.net_r > 0 ? "ok" : (d.net_r < 0 ? "bad" : "");
        var avgRTone = d.avg_r > 0 ? "ok" : (d.avg_r < 0 ? "bad" : "");
        var pfTone = d.pf != null ? (d.pf >= 1.2 ? "ok" : (d.pf < 1.0 ? "bad" : "warn")) : "";
        var ddTone = Number(d.max_dd_r || 0) < 0 ? "bad" : "";
        var osTone = d.one_shot_rate != null && d.one_shot_rate > 0 ? "teal" : "";
        var feeTone = Number(d.fee_r || 0) > 0 ? "warn" : "";
        var k = [
          ["Net PnL (USDT)", d.net_usdt == null ? "—" : (d.net_usdt >= 0 ? "+$" : "-$") + fmt(Math.abs(d.net_usdt), 2), (d.n || 0) + " closed" + nfMeta, "", netUsdTone],
          ["Net R", rowNum(d.net_r), "gross " + rowNum(d.gross_r), "", netRTone],
          ["Win Rate", d.win_rate == null ? "—" : (d.win_rate * 100).toFixed(1) + "%", "TP " + (d.tp_n || 0) + " · BE " + (d.be_n || 0) + " · SL " + (d.sl_n || 0) + (d.manual_n ? " · M " + d.manual_n : "") + (d.timeout_n ? " · TO " + d.timeout_n : ""), outcomeBarHtml(d), ""],
          ["Profit Factor", fmt(d.pf, 2), "worst " + rowNum(d.worst_r) + "R", "", pfTone],
          ["Max DD (R)", fmt(d.max_dd_r, 2), "peak-to-trough", "", ddTone],
          ["Avg R / Trade", rowNum(d.avg_r), "expectancy", "", avgRTone],
          ["One-Shot Trigger", osRate, "partial TP + BE", "", osTone],
          ["Fee Drag (R)", fmt(d.fee_r, 3), "round-trip cost", "", feeTone]
        ];
        document.getElementById("p2-kpis").innerHTML = k.map(function (x) {
          var tCls = x[4] ? (" tone-" + x[4]) : "";
          var vCls = x[4] ? (" " + x[4]) : "";
          return '<section class="card perf-kpi-card' + tCls + '"><div class="stat"><span class="label">' + esc(x[0]) + '</span><span class="value mono' + vCls + '" style="font-size:16px">' + esc(x[1]) + '</span>' + (x[2] ? '<span class="meta">' + esc(x[2]) + '</span>' : '') + (x[3] || '') + '</div></section>';
        }).join("");
        drawEquity(d.equity || [], metric, bas, d.net_usdt != null);
        var bySymBody = document.getElementById("p2-by-symbol");
        bySymBody.innerHTML = renderBySymbol(d.by_symbol || {}, sym);
        bySymBody.querySelectorAll("tr[data-p2-sym]").forEach(function (tr) {
          tr.onclick = function () {
            var picked = tr.getAttribute("data-p2-sym") || "";
            var selEl = document.getElementById("p2-symbol");
            if (!selEl) return;
            selEl.value = (selEl.value === picked) ? "" : picked;
            load();
          };
        });
        function renderGroupSections(data) {
          var sections = [
            {title: "Outcome", map: data.by_outcome || {}, fmtKey: function (k) { return outcomeBadge(k); }},
            {title: "Side", map: data.by_side || {}, fmtKey: function (k) { return sideBadge(k); }},
            {title: "Order Type", map: data.by_order_type || {}, skip: "unknown", fmtKey: function (k) { return badge(String(k || "").toUpperCase(), String(k).toLowerCase() === "limit" ? "gold" : "neutral"); }}
          ];
          var htmlRows = [];
          sections.forEach(function (sec) {
            var ks = Object.keys(sec.map).filter(function (k) { return !sec.skip || k !== sec.skip; });
            if (!ks.length) return;
            htmlRows.push('<tr class="grp-sec-row"><td colspan="4">' + esc(sec.title) + '</td></tr>');
            ks.forEach(function (k) {
              var r = sec.map[k] || {};
              var nr = Number(r.net_r || 0);
              var rCls = nr > 1e-6 ? "ok" : (nr < -1e-6 ? "bad" : "muted");
              var winStr = r.win_rate == null ? "—" : (r.win_rate * 100).toFixed(1) + "%";
              htmlRows.push(
                '<tr>' +
                  '<td data-label="' + esc(sec.title) + '">' + sec.fmtKey(k) + '</td>' +
                  '<td class="num mono" data-label="n">' + esc(r.n) + '</td>' +
                  '<td class="num mono ' + rCls + '" data-label="Net R">' + esc(rowNum(nr)) + 'R</td>' +
                  '<td class="num mono" data-label="Win">' + esc(winStr) + '</td>' +
                '</tr>'
              );
            });
          });
          return htmlRows.length ? htmlRows.join("") : '<tr><td colspan="4" class="muted">No data</td></tr>';
        }
        document.getElementById("p2-groups").innerHTML = renderGroupSections(d);
        var audLink = document.getElementById("p2-audits-link");
        if (audLink) audLink.href = "/audits" + (sym ? "?symbol=" + encodeURIComponent(sym) : "");
      } catch (e) {
        banner("v2-banner", "Load failed: " + (e && e.message ? e.message : String(e)), "warn");
      }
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
    var fmtFileTsLocal = C.fmtFileTsLocal || fmtFileTs;
    async function loadData() {
      var d;
      try {
        d = await api("/api/data");
        var bEl = document.getElementById("v2-banner");
        if (bEl) bEl.innerHTML = "";
      } catch (e) {
        banner("v2-banner", "Load failed: " + (e && e.message ? e.message : String(e)), "warn");
        var profEl = document.getElementById("data2-profile");
        if (profEl && profEl.innerHTML.indexOf("Loading") >= 0) {
          profEl.innerHTML = '<div class="card"><div class="empty">Failed to load config. Click Refresh to retry.</div></div>';
        }
        ["data2-instruments", "data2-symbols"].forEach(function (id) {
          var el = document.getElementById(id);
          if (el && el.innerHTML.indexOf("Loading") >= 0) el.innerHTML = '<tr><td colspan="8" class="muted" style="padding:18px;text-align:center">Failed to load data. Click Refresh to retry.</td></tr>';
        });
        return;
      }
      var upd = document.getElementById("data2-updated");
      if (upd) upd.textContent = "Local Time · refreshed " + new Date().toLocaleTimeString();
      var p = d.profile || {};
      var rt = d.runtime || {};
      var llm = rt.llm || {};
      var lg = rt.light_gate || {};
      var ep = rt.exit_policy || {};
      var os = ep.one_shot || {};
      var hg = rt.hard_guard || {};
      var ov = rt.overrides || {};

      function hasOv(file, prefixes) {
        var list = ov[file] || [];
        return prefixes.some(function (pre) {
          return list.some(function (k) { return k === pre || k.indexOf(pre + ".") === 0; });
        });
      }
      function ovTag(flag) {
        return flag ? '<span class="badge override" title="Overridden in config/timeframes/' + esc(p.id || "") + '/">OVERRIDE</span>' : "";
      }
      function keyTag(cfg) {
        if (cfg === true) return ' ' + badge("Key: OK", "bull");
        if (cfg === false) return ' ' + badge("Key: MISSING", "bear");
        return "";
      }
      function cfgCard(title, pill, kvs) {
        return '<section class="card"><div class="cfg-card-title"><h3>' + esc(title) + '</h3>' + pill + '</div>' +
          kvs.map(function (kv) {
            return '<div class="cfg-kv"><span class="k">' + esc(kv[0]) + ovTag(!!kv[2]) + '</span><span class="v mono">' + (kv[3] ? kv[1] : esc(kv[1])) + '</span></div>';
          }).join("") + '</section>';
      }

      var triggersOn = [
        lg.enable_near_prior_day_va ? "PDVA" : null,
        lg.enable_fresh_macro_breakout ? "Breakout" : null,
        lg.enable_fresh_macro_volume_surge ? "VolSurge" : null,
        lg.enable_vol_expansion ? "VolExp" : null,
        lg.enable_positioning_extreme ? "PosExt" : null
      ].filter(Boolean).join(" · ");

      var hb = ep.heartbeat || {};
      var hbIdle = hb.idle_tick_seconds != null ? hb.idle_tick_seconds : 15;
      var hbActive = hb.active_tick_seconds != null ? hb.active_tick_seconds : 5;
      var hbLabel = hbIdle + "s idle / " + hbActive + "s active";

      var fb = llm.fallback || {};
      var osOn = !!os.enabled;
      var cards = [
        cfgCard("Timeframe Profile", badge(p.id || "—", "bull"), [
          ["Micro / Macro", (p.micro || "—") + " / " + (p.macro || "—"), false],
          ["Decision Boundary", "Closed " + (p.macro || "1h") + " bar", false],
          ["Order / Exit Heartbeat", hbLabel, hasOv("execution", ["heartbeat"])],
          ["Cross Assets", (rt.cross_assets || []).join(", ") || "—", false]
        ]),
        cfgCard("LLM Strategy Engine", badge(llm.provider || "llm", "gold") + keyTag(llm.api_key_configured), [
          ["Model", llm.model || "—", hasOv("llm_strategy", ["model", "provider"])],
          ["Prompt / Posture", (llm.prompt_id || "—") + (llm.decision_posture ? " · " + llm.decision_posture : ""), hasOv("llm_strategy", ["prompt_id", "prompt_path", "decision_posture"])],
          ["Temp / Thinking", (llm.temperature != null ? llm.temperature : "—") + " · " + (llm.thinking != null ? llm.thinking : "—") + " (" + (llm.reasoning_effort || "—") + ")", hasOv("llm_strategy", ["temperature", "thinking", "reasoning_effort"])],
          ["Max Tokens / Timeout", (llm.max_output_tokens != null ? llm.max_output_tokens : "—") + " / " + (llm.timeout_seconds != null ? llm.timeout_seconds : "—") + "s", hasOv("llm_strategy", ["max_output_tokens", "timeout_seconds"])]
        ]),
        cfgCard("Light Gate (0-Cost Filter)", badge("ATR ≥ " + (lg.min_micro_atr_pct != null ? lg.min_micro_atr_pct : "—") + "%", "neutral"), [
          ["Active Triggers", triggersOn || "—", hasOv("llm_strategy", ["light_gate"])],
          ["Order Cooldown", (lg.cooldown_macro_bars != null ? lg.cooldown_macro_bars : 2) + "× macro (" + (lg.order_cooldown_hours != null ? lg.order_cooldown_hours : 2) + "h)", hasOv("llm_strategy", ["light_gate.cooldown_macro_bars"])],
          ["HOLD Cooldown", (lg.hold_cooldown_macro_bars != null ? lg.hold_cooldown_macro_bars : 2) + "× macro (" + (lg.hold_cooldown_hours != null ? lg.hold_cooldown_hours : 2) + "h)", hasOv("llm_strategy", ["light_gate.hold_cooldown_macro_bars"])],
          ["Fresh Event Bypass", lg.hold_fresh_event_bypass ? "ON (Breakout / VolSurge)" : "OFF", hasOv("llm_strategy", ["light_gate.hold_fresh_event_bypass"])]
        ]),
        cfgCard("One-Shot ExitPolicy v2", badge(osOn ? "ACTIVE" : "DISABLED", osOn ? "teal" : "neutral"), [
          ["Partial Trigger", osOn ? ("+" + (os.trigger_r != null ? os.trigger_r : 1.0) + "R (" + hbActive + "s active poll)") : "— (disabled)", hasOv("execution", ["one_shot_exit.trigger_r", "one_shot_exit.enabled"])],
          ["Partial Take Profit", osOn ? (os.partial_frac != null ? Math.round(os.partial_frac * 100) + "%" : "—") : "—", hasOv("execution", ["one_shot_exit.partial_frac"])],
          ["Runner Breakeven SL", osOn ? ("entry +" + (os.be_offset_r != null ? os.be_offset_r : 0.15) + "R") : "—", hasOv("execution", ["one_shot_exit.be_offset_r"])],
          ["Runner TP Floor", osOn ? ("max(orig TP, " + (os.min_runner_tp_r != null ? os.min_runner_tp_r : 2.0) + "R)") : "—", hasOv("execution", ["one_shot_exit.min_runner_tp_r"])]
        ]),
        cfgCard("Hard Guard & Cost Model", badge("fee_r ≤ " + (hg.max_fee_r != null ? hg.max_fee_r : 0.25), "warn"), [
          ["Max Fee / Risk", String(hg.max_fee_r != null ? hg.max_fee_r : 0.25) + "R", hasOv("llm_strategy", ["hard_guard.max_fee_r"])],
          ["Min Gross / Net R:R", String(hg.min_rr_gross != null ? hg.min_rr_gross : 1.0) + " / " + String(hg.min_rr_net != null ? hg.min_rr_net : 1.15), hasOv("llm_strategy", ["hard_guard.min_rr_gross", "hard_guard.min_rr_net"])],
          ["Max LIMIT Valid", (hg.max_limit_valid_macro_bars != null ? hg.max_limit_valid_macro_bars : 24) + "× macro (" + (hg.max_limit_valid_hours != null ? hg.max_limit_valid_hours : 24) + "h)", hasOv("llm_strategy", ["hard_guard.max_limit_valid_macro_bars"])],
          ["MARKET TTL / Fee", (hg.max_market_age_seconds != null ? hg.max_market_age_seconds : 300) + "s · " + (ep.round_trip_fee_pct != null ? ep.round_trip_fee_pct + "%" : "—"), hasOv("llm_strategy", ["hard_guard.max_market_age_seconds"])]
        ]),
        cfgCard("Payload & Failover", badge(llm.payload_profile || "full", "teal") + (fb.enabled ? keyTag(fb.api_key_configured) : ""), [
          ["Payload Profile", llm.payload_profile || "full", hasOv("llm_strategy", ["payload_profile"])],
          ["Auto Failover", fb.enabled ? ("ON (" + (fb.provider || "—") + ")") : "OFF", hasOv("llm_strategy", ["fallback"])],
          ["Fallback Model", fb.enabled ? (fb.model || "—") : "—", hasOv("llm_strategy", ["fallback.model"])],
          ["Fallback Effort", fb.enabled ? (fb.reasoning_effort || "—") : "—", hasOv("llm_strategy", ["fallback.reasoning_effort"])]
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
          '<td class="mono small" data-label="Active Engine"><span class="td-val">' + badge("LLM", "gold") + ' ' + esc(b.model || llm.model || "—") + ' · ' + esc(b.release || "—") + '</span></td>' +
          '<td class="num mono" data-label="Qty Prec">' + esc(x.precision_qty != null ? x.precision_qty : "—") + '</td>' +
          '<td class="num mono" data-label="Price Prec">' + esc(x.precision_price != null ? x.precision_price : "—") + '</td>' +
          '<td class="num mono" data-label="Min Qty">' + esc(x.min_order_qty != null ? x.min_order_qty : "—") + '</td>' +
          '<td class="num mono" data-label="SL Slip Buffer">' + esc(x.sl_slippage_buffer != null ? (x.sl_slippage_buffer + " USDT") : "—") + '</td>' +
          '<td class="num mono" data-label="Maker / Taker">' + esc(feeTxt) + '</td></tr>';
      }).join("") || '<tr><td colspan="8" class="muted">No instruments configured.</td></tr>';

      var rows = Object.keys(d.symbols || {}).map(function (s) {
        var x = d.symbols[s] || {}; var c = x.decisions || {}; var led = x.ledger || {}; var fc = x.forecast || {};
        var fcAge = fc.age_hours != null ? Number(fc.age_hours) : null;
        var fcReadyAll = fc.targets_ready >= fc.targets_total && fc.targets_total > 0;
        var fcCls = !fcReadyAll ? "warn" : (fc.stale ? (fcAge != null && fcAge >= 24 ? "bear" : "warn") : "bull");
        var fcLbl = (fc.targets_ready || 0) + "/" + (fc.targets_total || 4) + (fc.stale && fcAge != null ? (" · " + Math.round(fcAge) + "h stale") : "");
        var fcBadge = badge(fcLbl, fcCls);
        var microLbl = p.micro || "15m";
        var macroLbl = p.macro || "1h";
        var microTxt = x.raw_last_micro ? fmtTs(x.raw_last_micro) : "—";
        var macroTxt = x.raw_last_macro ? fmtTs(x.raw_last_macro) : "—";
        var rawHtml = '<span class="td-val"><span class="muted">' + esc(microLbl) + ':</span> ' + esc(microTxt) + '<br><span class="muted">' + esc(macroLbl) + ':</span> ' + esc(macroTxt) + '</span>';
        var obsTsTxt = x.last_ms ? fmtTs(x.last_ms) : (x.last ? fmtFileTsLocal(x.last) : "");
        var fcTsTxt = fc.last_ms ? fmtTs(fc.last_ms) : (fc.last ? fmtFileTsLocal(fc.last) : "");
        var actTotal = c.actual_audits_total != null ? c.actual_audits_total : (c.execution_outcome_audit || 0);
        var actMeta = (c.actual_unfilled || c.actual_paper)
          ? (' <span class="small muted">(' + (c.actual_filled || 0) + ' fill' + (c.actual_unfilled ? ' · ' + c.actual_unfilled + ' nf' : '') + (c.actual_paper ? ' · ' + c.actual_paper + ' paper' : '') + ')</span>')
          : '';
        var paperClosed = led.paper_closed || 0;
        return '<tr><td class="mono" data-label="Symbol"><b>' + esc(s) + '</b></td>' +
          '<td class="mono small" data-label="Raw Latest (' + esc(microLbl + ' / ' + macroLbl) + ')">' + rawHtml + '</td>' +
          '<td class="num" data-label="Observations"><span class="td-val">' + esc(x.observations) + (obsTsTxt ? ' <span class="small muted">(' + esc(obsTsTxt) + ')</span>' : '') + '</span></td>' +
          '<td class="mono small" data-label="TimesFM Forecast"><span class="td-val">' + fcBadge + (fcTsTxt ? ' <span class="muted">' + esc(fcTsTxt) + '</span>' : '') + '</span></td>' +
          '<td class="num" data-label="LLM Runs">' + esc(c.llm_strategy_run || 0) + '</td>' +
          '<td class="num" data-label="LLM Audits">' + esc(c.llm_outcome_audit || 0) + '</td>' +
          '<td class="num" data-label="Actual Audits"><span class="td-val">' + esc(actTotal) + actMeta + '</span></td>' +
          '<td class="num" data-label="Ledger Closed"><span class="td-val">' + esc(led.closed || 0) + (paperClosed ? ' <span class="small muted">(paper ' + esc(paperClosed) + ')</span>' : '') + '</span></td></tr>';
      }).join("");
      document.getElementById("data2-symbols").innerHTML = rows || '<tr><td colspan="8" class="muted">No symbols.</td></tr>';
    }
    var refBtn = document.getElementById("data2-refresh");
    if (refBtn) refBtn.onclick = loadData;
    await loadData();
  }


  window.BSDashPages = window.BSDashPages || {};
  window.BSDashPages.performance = initPerformance;
  window.BSDashPages.data = initData;
})();
