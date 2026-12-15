/* BinaryStar dashboard — Performance. */
(function () {
  "use strict";

  var BS = window.BSv2 || {};
  var U = BS.util || {};
  var esc = U.esc || function (v) { return String(v == null ? "" : v); };
  var getJSON = BS.getJSON;
  var parseDate = U.parseDate || function (v) { return new Date(v); };

  var trades = [];        // 有 order 的 decision（表格）
  var decisions = [];     // 全部 decision（含 HOLD；Decision quality 图）
  var equityPoints = [];
  var SVG_NS = "http://www.w3.org/2000/svg";

  function el(name, attrs) {
    var node = document.createElementNS(SVG_NS, name);
    Object.keys(attrs || {}).forEach(function (k) { node.setAttribute(k, attrs[k]); });
    return node;
  }

  function setKpi(id, text, cls, meta) {
    var node = document.getElementById(id);
    if (node) { node.textContent = text; if (cls) node.className = "value " + cls; }
    if (meta != null) {
      var m = document.getElementById(id + "-meta");
      if (m) m.textContent = meta;
    }
  }

  /* ── KPIs ───────────────────────────────────────────── */
  function renderKpis(p) {
    var pnl = p.net_pnl_pct || 0;
    setKpi("k-pnl", (pnl > 0 ? "+" : "") + pnl.toFixed(2) + "R", pnl >= 0 ? "ok" : "bad");
    setKpi("k-win", (p.win_rate || 0).toFixed(1) + "%", null,
      (p.total_wins || 0) + "W / " + (p.total_losses || 0) + "L");
    setKpi("k-dd", (p.max_drawdown_pct || 0).toFixed(2) + "R", (p.max_drawdown_pct || 0) > 0 ? "warn" : null);
    setKpi("k-calmar", (p.calmar_ratio || 0).toFixed(2), null);
    var hint = document.getElementById("eq-hint");
    if (hint) {
      hint.textContent = p.total_audited + " 条已审计 · 成交 " + p.total_filled;
    }
  }

  /* ── Chart helpers ──────────────────────────────────── */
  function chartSize(svg) {
    var w = svg.clientWidth || (svg.parentElement && svg.parentElement.clientWidth) || 800;
    return { w: Math.max(320, Math.round(w)), h: 240 };
  }

  function resetSvg(svg, w, h) {
    while (svg.firstChild) svg.removeChild(svg.firstChild);
    svg.setAttribute("viewBox", "0 0 " + w + " " + h);
    // Uniform scaling: no distortion of circles / text / line width.
    svg.setAttribute("preserveAspectRatio", "xMidYMid meet");
  }

  function text(svg, str, x, y, anchor, fill, size) {
    var node = el("text", {
      x: x, y: y, fill: fill || "#6f8098", "font-size": size || 10,
      "text-anchor": anchor || "start",
      "font-family": "Inter, -apple-system, sans-serif",
    });
    node.textContent = str;
    svg.appendChild(node);
    return node;
  }

  /* ── Equity curve ───────────────────────────────────── */
  function renderEquity(points) {
    var svg = document.getElementById("p-equity");
    if (!svg) return;
    var size = chartSize(svg), W = size.w, H = size.h;
    resetSvg(svg, W, H);
    var padL = 52, padR = 14, padT = 14, padB = 24;

    if (!points || points.length < 2) {
      text(svg, "数据不足（至少需要 2 条已审计会话）", W / 2, H / 2, "middle", "#6f8098", 12);
      return;
    }

    var values = points.map(function (p) { return p.cumulative_pnl_pct || 0; });
    var minV = Math.min.apply(null, values.concat([0]));
    var maxV = Math.max.apply(null, values.concat([0]));
    var span = maxV - minV || 1;
    var iw = W - padL - padR, ih = H - padT - padB;

    function x(i) { return padL + (i / (points.length - 1)) * iw; }
    function y(v) { return padT + (1 - (v - minV) / span) * ih; }

    var up = values[values.length - 1] >= 0;
    var main = up ? "#3fb968" : "#e2574c";

    // horizontal grid + y labels
    [maxV, 0, minV].forEach(function (v) {
      svg.appendChild(el("line", {
        x1: padL, x2: W - padR, y1: y(v), y2: y(v),
        stroke: v === 0 ? "#334155" : "#233043", "stroke-width": 1,
        "stroke-dasharray": v === 0 ? "4 4" : "2 4",
      }));
      text(svg, v.toFixed(1) + "%", padL - 8, y(v) + 3, "end");
    });

    var pts = values.map(function (v, i) {
      return x(i).toFixed(1) + "," + y(v).toFixed(1);
    }).join(" ");

    // area fill under the line
    var area = "M" + x(0).toFixed(1) + "," + y(minV).toFixed(1) + " L" +
      values.map(function (v, i) { return x(i).toFixed(1) + "," + y(v).toFixed(1); }).join(" L") +
      " L" + x(values.length - 1).toFixed(1) + "," + y(minV).toFixed(1) + " Z";
    svg.appendChild(el("path", {
      d: area, fill: up ? "rgba(63,185,104,0.14)" : "rgba(226,87,76,0.14)", stroke: "none",
    }));

    svg.appendChild(el("polyline", {
      points: pts, fill: "none", stroke: main, "stroke-width": 2,
      "stroke-linejoin": "round", "stroke-linecap": "round",
    }));

    // last point marker
    var lastX = x(values.length - 1), lastY = y(values[values.length - 1]);
    svg.appendChild(el("circle", { cx: lastX, cy: lastY, r: 3.2, fill: main }));

    text(svg, fmtTime(points[0].time), padL, H - 6);
    text(svg, fmtTime(points[points.length - 1].time), W - padR, H - 6, "end");
  }

  /* ── Decision quality: x = 时间 · y = 信心 · 气泡 = 盈亏 ── */
  var CONF_ORDER = ["high", "medium", "low"];      // 从上到下

  function confOf(t) {
    var c = String(t.confidence || "").toLowerCase();
    return c === "high" || c === "medium" || c === "low" ? c : "";
  }
  function confBadge(c) {
    if (!c) return '<span class="badge neutral">—</span>';
    return '<span class="badge ' + (c === "high" ? "gold" : "neutral") + '">' + esc(c) + "</span>";
  }
  function shortTime(iso) {
    var d = parseDate(iso);
    if (!d || isNaN(d.getTime())) return String(iso || "");
    return (d.getMonth() + 1) + "/" + d.getDate() + " " +
      String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0");
  }
  function filteredDecisions() {
    var sym = document.getElementById("t-symbol").value;
    return decisions.filter(function (t) { return !sym || t.symbol === sym; });
  }

  function renderScatter(list) {
    var svg = document.getElementById("p-scatter");
    if (!svg) return;
    var size = chartSize(svg), W = size.w, H = size.h;
    resetSvg(svg, W, H);
    var padL = 62, padR = 18, padT = 20, padB = 28;
    var iw = W - padL - padR, ih = H - padT - padB;

    var rows = CONF_ORDER.slice();
    if (list.some(function (t) { return !confOf(t); })) rows.push("");
    var bandH = ih / rows.length;
    function yOf(conf) {
      var i = rows.indexOf(conf);
      if (i < 0) i = rows.length - 1;
      return padT + bandH * (i + 0.5);
    }

    var times = list.map(function (t) { return parseDate(t.time); })
      .filter(function (d) { return d && !isNaN(d.getTime()); });
    if (!list.length || !times.length) {
      text(svg, "暂无决策样本（先跑 decision 阶段）", W / 2, H / 2, "middle", "#6f8098", 12);
      return;
    }
    var tMin = Math.min.apply(null, times.map(function (d) { return d.getTime(); }));
    var tMax = Math.max.apply(null, times.map(function (d) { return d.getTime(); }));
    if (tMax === tMin) { tMin -= 3600000; tMax += 3600000; }
    function xOf(iso) {
      var d = parseDate(iso);
      if (!d || isNaN(d.getTime())) return padL;
      return padL + ((d.getTime() - tMin) / (tMax - tMin)) * iw;
    }

    // confidence 带 + 行标签
    rows.forEach(function (conf, i) {
      var y0 = padT + bandH * i;
      if (i % 2 === 1) {
        svg.appendChild(el("rect", { x: padL, y: y0, width: iw, height: bandH, fill: "#ffffff", "fill-opacity": 0.02 }));
      }
      svg.appendChild(el("line", { x1: padL, x2: W - padR, y1: y0, y2: y0, stroke: "#233043", "stroke-width": 1 }));
      text(svg, conf || "—", padL - 10, y0 + bandH / 2 + 3, "end", "#8a9bb0", 10);
    });
    svg.appendChild(el("line", { x1: padL, x2: W - padR, y1: padT + ih, y2: padT + ih, stroke: "#233043", "stroke-width": 1 }));

    // 时间轴（4 个刻度）
    for (var k = 0; k < 4; k++) {
      var tx = padL + (iw * k) / 3;
      var tv = new Date(tMin + ((tMax - tMin) * k) / 3).toISOString();
      svg.appendChild(el("line", {
        x1: tx, x2: tx, y1: padT, y2: padT + ih,
        stroke: "#233043", "stroke-width": 1, "stroke-dasharray": "2 4",
      }));
      text(svg, shortTime(tv), tx, H - 8, k === 0 ? "start" : k === 3 ? "end" : "middle");
    }
    text(svg, "信心", 12, padT + 2, "start", "#6f8098", 9);
    text(svg, "时间 →", W - padR, padT - 6, "end", "#6f8098", 9);

    // 气泡大小 = |P&L|（相对本图最大）；HOLD = 小灰点
    var pnls = list.map(function (t) { return t.pnl_pct == null ? null : Math.abs(Number(t.pnl_pct)); })
      .filter(function (v) { return v != null && isFinite(v); });
    var maxAbs = pnls.length ? Math.max.apply(null, pnls) : 1;

    list.forEach(function (t) {
      var cx = xOf(t.time), cy = yOf(confOf(t));
      var isHold = t.status === "hold" || t.tp_sl_result === "HOLD";
      var pnl = t.pnl_pct == null ? null : Number(t.pnl_pct);
      var r, fill, stroke, sw, dash = "";
      if (isHold) {
        r = 3; fill = "#6f8098"; stroke = "none"; sw = 0;
      } else if (pnl == null) {
        r = 5.5; fill = "none"; stroke = "#8a9bb0"; sw = 1.6;
        if (t.status === "open") dash = "3 2";      // 未定（open / pending）虚线；no_fill 实线
      } else {
        r = 5 + 9 * Math.sqrt(Math.abs(pnl) / maxAbs);
        fill = pnl >= 0 ? "#3fb968" : "#e2574c";
        stroke = "none"; sw = 0;
      }
      var attrs = {
        cx: cx.toFixed(1), cy: cy.toFixed(1), r: r.toFixed(1),
        fill: fill, stroke: stroke, "stroke-width": sw, "pointer-events": "all",
      };
      if (dash) attrs["stroke-dasharray"] = dash;
      if (pnl != null) attrs["fill-opacity"] = 0.82;
      var c = el("circle", attrs);
      var title = el("title", {});
      var parts = [t.symbol || "", shortTime(t.time), "信心 " + (confOf(t) || "—")];
      if (isHold) parts.push("HOLD（未下单）");
      else {
        parts.push(t.strategy_id || "", t.tp_sl_result || "");
        if (pnl != null) parts.push((pnl >= 0 ? "+" : "") + pnl.toFixed(2) + "R");
        if (t.rr != null) parts.push("RR " + Number(t.rr).toFixed(2));
      }
      title.textContent = parts.filter(Boolean).join(" · ");
      c.appendChild(title);
      if (t.key) {
        c.style.cursor = "pointer";
        c.addEventListener("click", function () {
          location.href = "/decisions/" + encodeURIComponent(t.key);
        });
      }
      svg.appendChild(c);
    });
  }

  /* ── Trades table ───────────────────────────────────── */
  function resultKind(t) {
    var r = String(t.tp_sl_result || "").toUpperCase();
    if (r.indexOf("TP") === 0) return "tp";
    if (r.indexOf("SL") === 0) return "sl";
    return "other";
  }

  function resultBadge(t) {
    if (t.status === "open") return '<span class="badge warn">OPEN</span>';
    if (t.is_filled === false) return '<span class="badge neutral">UNFILLED</span>';
    var k = resultKind(t);
    if (k === "tp") return '<span class="badge bull">TP</span>';
    if (k === "sl") return '<span class="badge bear">SL</span>';
    return '<span class="badge neutral">' + esc(t.tp_sl_result || "—") + "</span>";
  }

  var tradePage = 0;
  var tradeLimit = 50;

  function tradeKind(t) {
    if (t.status === "open") return "OPEN";
    if (t.is_filled === false) return "UNFILLED";
    var r = String(t.tp_sl_result || "").toUpperCase();
    if (r.indexOf("TP") === 0) return "TP";
    if (r.indexOf("SL") === 0) return "SL";
    return "NEITHER";
  }

  function filteredTrades() {
    var sym = document.getElementById("t-symbol").value;
    var res = document.getElementById("t-result").value;
    var dir = document.getElementById("t-dir").value;
    return trades.filter(function (t) {
      if (sym && t.symbol !== sym) return false;
      if (res && tradeKind(t) !== res) return false;
      if (dir && String(t.opinion || "").toUpperCase() !== dir) return false;
      return true;
    });
  }

  function renderTradePager(total) {
    var box = document.getElementById("t-pager");
    if (!box) return;
    var first = total ? tradePage * tradeLimit + 1 : 0;
    var last = Math.min(total, (tradePage + 1) * tradeLimit);
    box.innerHTML =
      '<button class="btn sm" id="t-prev"' + (tradePage === 0 ? " disabled" : "") + ">← 上一页</button>" +
      '<span class="small muted">' + first + "–" + last + " / " + total + " · 第 " + (tradePage + 1) + " 页</span>" +
      '<button class="btn sm" id="t-next"' +
        ((tradePage + 1) * tradeLimit >= total ? " disabled" : "") + ">下一页 →</button>";
    var prev = document.getElementById("t-prev");
    var next = document.getElementById("t-next");
    if (prev) prev.onclick = function () { if (tradePage > 0) { tradePage -= 1; renderTrades(); } };
    if (next) next.onclick = function () {
      if ((tradePage + 1) * tradeLimit < total) { tradePage += 1; renderTrades(); }
    };
  }

  function renderTrades() {
    var rows = filteredTrades();
    var count = document.getElementById("t-count");

    var body = document.getElementById("t-body");
    if (!rows.length) {
      if (count) count.textContent = "本页 0 条 · 共 " + trades.length + " 条";
      body.innerHTML = '<tr><td colspan="7" class="muted">没有匹配的交易记录。</td></tr>';
      renderTradePager(0);
      return;
    }

    var startIdx = tradePage * tradeLimit;
    if (startIdx >= rows.length) { tradePage = 0; startIdx = 0; }
    var pageRows = rows.slice(startIdx, startIdx + tradeLimit);

    if (count) {
      count.textContent = "本页 " + pageRows.length + " 条 · 共 " + trades.length + " 条";
    }
    body.innerHTML = pageRows.map(function (t) {
      var pnl = t.pnl_pct;
      var pnlCls = pnl == null ? "" : pnl >= 0 ? "ok" : "bad";
      return "<tr>" +
        '<td class="num" data-label="Time">' + esc(fmtTime(t.time)) + "</td>" +
        '<td class="sym" data-label="Symbol">' + esc(t.symbol || "—") + "</td>" +
        '<td data-label="Direction">' + dirBadge(t.opinion) + "</td>" +
        '<td data-label="Strategy">' + esc(t.strategy_id || "—") + "</td>" +
        '<td data-label="Conf">' + confBadge(confOf(t)) + "</td>" +
        '<td data-label="Result">' + resultBadge(t) + "</td>" +
        '<td class="num ' + pnlCls + '" data-label="P&L %">' + (pnl != null ? (pnl > 0 ? "+" : "") + pnl.toFixed(2) : "—") + "</td>" +
      "</tr>";
    }).join("");
    renderTradePager(rows.length);
  }

  function fmtTime(iso) {
    var d = parseDate(iso);
    return !d || isNaN(d.getTime()) ? (iso || "—") : d.toLocaleString([], {
      month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit",
    });
  }
  function dirBadge(opinion) {
    var cls = opinion === "BULLISH" ? "bull" : opinion === "BEARISH" ? "bear" : "neutral";
    return '<span class="badge ' + cls + '">' + esc(opinion || "—") + "</span>";
  }

  function fillSymbols() {
    var sel = document.getElementById("t-symbol");
    if (!sel) return;
    var seen = {};
    trades.concat(decisions).forEach(function (t) { if (t.symbol) seen[t.symbol] = true; });
    Object.keys(seen).sort().forEach(function (sym) {
      var o = document.createElement("option");
      o.value = sym;
      o.textContent = sym;
      sel.appendChild(o);
    });
  }

  /* ── Load + resize ──────────────────────────────────── */
  function drawCharts() {
    renderEquity(equityPoints);
    renderScatter(filteredDecisions());
  }

  function fillStrategies(list) {
    var sel = document.getElementById("t-strategy");
    if (!sel) return;
    var current = sel.value;
    sel.innerHTML = '<option value="">全部</option>';
    (list || []).forEach(function (name) {
      var o = document.createElement("option");
      o.value = name; o.textContent = name;
      if (name === current) o.selected = true;
      sel.appendChild(o);
    });
  }

  function loadAll(strategy) {
    var q = strategy ? "?strategy=" + encodeURIComponent(strategy) : "";
    getJSON("/api/performance" + q).then(function (p) {
      renderKpis(p);
      equityPoints = p.equity_curve || [];
      renderEquity(equityPoints);
      fillStrategies(p.strategies || []);
    }).catch(function () {});
    getJSON("/api/trades" + q).then(function (d) {
      trades = (d.trades || []).slice().sort(function (a, b) {
        return String(b.time || "").localeCompare(String(a.time || ""));
      });
      fillSymbols();
      renderTrades();
    }).catch(function () {});
    // 全部决策（含 HOLD）→ Decision quality 图
    getJSON("/api/trades?scope=decisions" + (strategy ? "&strategy=" + encodeURIComponent(strategy) : "")).then(function (d) {
      decisions = d.trades || [];
      fillSymbols();
      renderScatter(filteredDecisions());
    }).catch(function () {});
  }

  loadAll("");

  var strategySel = document.getElementById("t-strategy");
  if (strategySel) {
    strategySel.addEventListener("change", function () {
      loadAll(strategySel.value);
    });
  }

  ["t-symbol", "t-result", "t-dir"].forEach(function (id) {
    var el = document.getElementById(id);
    if (!el) return;
    el.addEventListener(el.tagName === "INPUT" ? "input" : "change", function () {
      tradePage = 0;
      renderTrades();
      if (id === "t-symbol") renderScatter(filteredDecisions());
    });
  });

  var limitSel = document.getElementById("t-limit");
  if (limitSel) {
    limitSel.addEventListener("change", function () {
      tradeLimit = parseInt(limitSel.value, 10) || 50;
      tradePage = 0;
      renderTrades();
    });
  }

  var resizeTimer = null;
  window.addEventListener("resize", function () {
    if (resizeTimer) clearTimeout(resizeTimer);
    resizeTimer = setTimeout(drawCharts, 150);
  });
})();
