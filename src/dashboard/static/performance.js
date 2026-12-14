/* BinaryStar dashboard v2 — Performance. */
(function () {
  "use strict";

  var BS = window.BSv2 || {};
  var U = BS.util || {};
  var esc = U.esc || function (v) { return String(v == null ? "" : v); };
  var getJSON = BS.getJSON;
  var parseDate = U.parseDate || function (v) { return new Date(v); };

  var trades = [];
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
      hint.textContent = p.total_audited + " 条已审计 · 成交 " + p.total_filled +
        " · 平均置信度 " + (p.avg_confidence != null ? p.avg_confidence : "—");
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

  /* ── Scatter: confidence vs P&L ─────────────────────── */
  function resultKind(t) {
    var r = String(t.tp_sl_result || "").toUpperCase();
    if (r.indexOf("TP") === 0) return "tp";
    if (r.indexOf("SL") === 0) return "sl";
    return "other";
  }
  function resultColor(t) {
    var k = resultKind(t);
    return k === "tp" ? "#3fb968" : k === "sl" ? "#e2574c" : "#8a9bb0";
  }

  function renderScatter(list) {
    var svg = document.getElementById("p-scatter");
    if (!svg) return;
    var size = chartSize(svg), W = size.w, H = size.h;
    resetSvg(svg, W, H);
    var padL = 46, padR = 16, padT = 14, padB = 26;
    var iw = W - padL - padR, ih = H - padT - padB;

    var filled = list.filter(function (t) { return t.is_filled && t.pnl_pct != null; });
    var vals = filled.map(function (t) { return Number(t.pnl_pct); }).filter(function (v) { return isFinite(v); });
    var maxV = vals.length ? Math.max.apply(null, vals.concat([0.05])) : 0.05;
    var minV = vals.length ? Math.min.apply(null, vals.concat([-0.05])) : -0.05;
    var span = (maxV - minV) || 1;
    var padY = span * 0.10;
    var hi = maxV + padY, lo = minV - padY;

    function x(conf) { return padL + (Math.max(0, Math.min(100, conf)) / 100) * iw; }
    function y(v) { return padT + ((hi - v) / (hi - lo)) * ih; }

    // y grid at the real data extremes + zero (not a synthetic symmetric range)
    [maxV, 0, minV].forEach(function (v) {
      svg.appendChild(el("line", {
        x1: padL, x2: W - padR, y1: y(v), y2: y(v),
        stroke: v === 0 ? "#334155" : "#233043", "stroke-width": 1,
        "stroke-dasharray": v === 0 ? "4 4" : "2 4",
      }));
      text(svg, (v > 0 ? "+" : "") + v.toFixed(2) + "%", padL - 8, y(v) + 3, "end");
    });
    // axis titles
    text(svg, "P&L %", padL, padT - 4, "start", "#6f8098", 9);
    text(svg, "confidence →", W - padR, padT - 4, "end", "#6f8098", 9);
    // x labels
    [0, 50, 100].forEach(function (v) {
      text(svg, "conf " + v, x(v), H - 8, v === 0 ? "start" : v === 100 ? "end" : "middle");
    });

    if (!filled.length) {
      text(svg, "暂无已成交样本", W / 2, H / 2, "middle", "#6f8098", 12);
      return;
    }

    filled.forEach(function (t) {
      var cx = x(t.confidence || 0);
      var cy = y(t.pnl_pct);
      var kind = resultKind(t);
      var color = resultColor(t);
      // Bubble size shows the size of the outcome (legacy timeline semantics).
      var r = Math.max(3, Math.min(9, 3 + Math.abs(t.pnl_pct) * 3));
      var c = el("circle", {
        cx: cx.toFixed(1), cy: cy.toFixed(1), r: r.toFixed(1),
        fill: kind === "other" ? "none" : color,
        stroke: color,
        "stroke-width": kind === "other" ? 1.5 : 0,
        "fill-opacity": 0.85,
        "pointer-events": "all",
      });
      var title = el("title", {});
      title.textContent = (t.symbol || "") + " · " + (t.time || "").slice(0, 10) +
        " · quality " + Math.round(t.confidence || 0) +
        " · " + t.pnl_pct + "% · " + (t.tp_sl_result || "");
      c.appendChild(title);
      var detail = t.detail_filename || t.session_filename;
      if (detail) {
        c.style.cursor = "pointer";
        c.addEventListener("click", function () {
          location.href = "/decisions/" + encodeURIComponent(detail);
        });
      }
      svg.appendChild(c);
    });
  }

  /* ── Trades table ───────────────────────────────────── */
  function resultBadge(t) {
    if (!t.is_filled) return '<span class="badge neutral">UNFILLED</span>';
    var k = resultKind(t);
    if (k === "tp") return '<span class="badge bull">TP</span>';
    if (k === "sl") return '<span class="badge bear">SL</span>';
    return '<span class="badge neutral">' + esc(t.tp_sl_result || "—") + "</span>";
  }

  var tradePage = 0;
  var tradeLimit = 50;

  function tradeKind(t) {
    if (!t.is_filled) return "UNFILLED";
    var r = String(t.tp_sl_result || "").toUpperCase();
    if (r.indexOf("TP") === 0) return "TP";
    if (r.indexOf("SL") === 0) return "SL";
    return "NEITHER";
  }

  function filteredTrades() {
    var sym = document.getElementById("t-symbol").value;
    var res = document.getElementById("t-result").value;
    var dir = document.getElementById("t-dir").value;
    var q = (document.getElementById("t-search").value || "").trim().toLowerCase();
    return trades.filter(function (t) {
      if (sym && t.symbol !== sym) return false;
      if (res && tradeKind(t) !== res) return false;
      if (dir && String(t.opinion || "").toUpperCase() !== dir) return false;
      if (q) {
        var hay = [t.symbol, t.session_filename, t.tp_sl_result,
                   t.is_filled ? "filled" : "unfilled"].join(" ").toLowerCase();
        if (hay.indexOf(q) === -1) return false;
      }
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
        '<td class="num" data-label="Quality">' + (t.confidence != null ? Math.round(t.confidence) : "—") + "</td>" +
        '<td data-label="Result">' + resultBadge(t) + "</td>" +
        '<td class="num ' + pnlCls + '" data-label="P&L %">' + (pnl != null ? (pnl > 0 ? "+" : "") + pnl.toFixed(2) : "—") + "</td>" +
        '<td>' + (t.detail_filename || t.session_filename
          ? '<a class="btn sm" href="/decisions/' +
            encodeURIComponent(t.detail_filename || t.session_filename) + '">查看</a>'
          : "") + "</td>" +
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
    var seen = {};
    trades.forEach(function (t) { if (t.symbol) seen[t.symbol] = true; });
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
    renderScatter(trades);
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
      renderScatter(trades);
      renderTrades();
    }).catch(function () {});
  }

  loadAll("");

  var strategySel = document.getElementById("t-strategy");
  if (strategySel) {
    strategySel.addEventListener("change", function () {
      loadAll(strategySel.value);
    });
  }

  ["t-symbol", "t-result", "t-dir", "t-search"].forEach(function (id) {
    var el = document.getElementById(id);
    if (!el) return;
    el.addEventListener(el.tagName === "INPUT" ? "input" : "change", function () {
      tradePage = 0;
      renderTrades();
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
