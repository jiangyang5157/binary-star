/* BinaryStar dashboard v2 — Performance. */
(function () {
  "use strict";

  var BS = window.BSv2 || {};
  var U = BS.util || {};
  var esc = U.esc || function (v) { return String(v == null ? "" : v); };
  var getJSON = BS.getJSON;

  var trades = [];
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
    setKpi("k-pnl", (pnl > 0 ? "+" : "") + pnl.toFixed(2) + "%", pnl >= 0 ? "ok" : "bad");
    setKpi("k-win", (p.win_rate || 0).toFixed(1) + "%", null,
      (p.total_wins || 0) + "W / " + (p.total_losses || 0) + "L");
    setKpi("k-dd", (p.max_drawdown_pct || 0).toFixed(2) + "%", (p.max_drawdown_pct || 0) > 0 ? "warn" : null);
    setKpi("k-calmar", (p.calmar_ratio || 0).toFixed(2), null);
    var hint = document.getElementById("eq-hint");
    if (hint) {
      hint.textContent = p.total_audited + " 条已审计 · 成交 " + p.total_filled +
        " · 平均置信度 " + (p.avg_confidence != null ? p.avg_confidence : "—");
    }
  }

  /* ── Equity curve ───────────────────────────────────── */
  function renderEquity(points) {
    var svg = document.getElementById("p-equity");
    if (!svg) return;
    while (svg.firstChild) svg.removeChild(svg.firstChild);
    var W = 800, H = 240, pad = 12;
    if (!points || points.length < 2) {
      var msg = el("text", { x: W / 2, y: H / 2, "text-anchor": "middle", fill: "#6f8098", "font-size": "12" });
      msg.textContent = "数据不足（至少需要 2 条已审计会话）";
      svg.appendChild(msg);
      return;
    }
    var values = points.map(function (p) { return p.cumulative_pnl_pct || 0; });
    var minV = Math.min.apply(null, values.concat([0]));
    var maxV = Math.max.apply(null, values.concat([0]));
    var span = maxV - minV || 1;
    function x(i) { return pad + (i / (points.length - 1)) * (W - pad * 2); }
    function y(v) { return H - pad - ((v - minV) / span) * (H - pad * 2); }

    // zero baseline
    svg.appendChild(el("line", { x1: pad, x2: W - pad, y1: y(0), y2: y(0), stroke: "#324258", "stroke-dasharray": "4 4" }));

    var pts = values.map(function (v, i) { return x(i).toFixed(1) + "," + y(v).toFixed(1); }).join(" ");
    var up = values[values.length - 1] >= 0;
    svg.appendChild(el("polyline", {
      points: pts, fill: "none",
      stroke: up ? "#3fb968" : "#e2574c", "stroke-width": "2",
    }));

    function label(text, lx, ly, anchor) {
      var t = el("text", {
        x: lx, y: ly, fill: "#6f8098", "font-size": "10", "text-anchor": anchor || "start",
      });
      t.textContent = text;
      svg.appendChild(t);
    }
    label("max " + maxV.toFixed(2) + "%", pad, pad + 9);
    label("min " + minV.toFixed(2) + "%", pad, H - pad);
    label(fmtTime(points[0].time), pad, H - 2);
    label(fmtTime(points[points.length - 1].time), W - pad, H - 2, "end");
  }

  /* ── Scatter ────────────────────────────────────────── */
  function renderScatter(list) {
    var svg = document.getElementById("p-scatter");
    if (!svg) return;
    while (svg.firstChild) svg.removeChild(svg.firstChild);
    var W = 800, H = 240, pad = 16;
    var filled = list.filter(function (t) { return t.is_filled && t.pnl_pct != null; });
    if (!filled.length) {
      var msg = el("text", { x: W / 2, y: H / 2, "text-anchor": "middle", fill: "#6f8098", "font-size": "12" });
      msg.textContent = "暂无已成交样本";
      svg.appendChild(msg);
      return;
    }
    svg.appendChild(el("line", { x1: pad, x2: W - pad, y1: H / 2, y2: H / 2, stroke: "#324258", "stroke-dasharray": "4 4" }));

    var maxAbs = Math.max.apply(null, filled.map(function (t) { return Math.abs(t.pnl_pct); }).concat([1]));
    filled.forEach(function (t) {
      var conf = Math.max(0, Math.min(100, t.confidence || 0));
      var cx = pad + (conf / 100) * (W - pad * 2);
      var cy = H / 2 - (t.pnl_pct / maxAbs) * (H / 2 - pad);
      var r = 3.4;
      var color = "#8a9bb0";
      if (t.tp_sl_result === "TP") color = "#3fb968";
      else if (t.tp_sl_result === "SL") color = "#e2574c";
      var c = el("circle", { cx: cx.toFixed(1), cy: cy.toFixed(1), r: r, fill: color, opacity: "0.85" });
      c.appendChild(el("title")).textContent = (t.symbol || "") + " · conf " + Math.round(conf) + " · " + t.pnl_pct + "%";
      svg.appendChild(c);
    });
  }

  /* ── Trades table ───────────────────────────────────── */
  function resultBadge(t) {
    if (!t.is_filled) return '<span class="badge neutral">UNFILLED</span>';
    if (t.tp_sl_result === "TP") return '<span class="badge bull">TP</span>';
    if (t.tp_sl_result === "SL") return '<span class="badge bear">SL</span>';
    return '<span class="badge neutral">' + esc(t.tp_sl_result || "—") + "</span>";
  }

  function renderTrades() {
    var symbol = document.getElementById("t-symbol").value;
    var rows = trades.filter(function (t) { return !symbol || t.symbol === symbol; });
    var body = document.getElementById("t-body");
    var count = document.getElementById("t-count");
    if (count) count.textContent = rows.length + " 条";

    if (!rows.length) {
      body.innerHTML = '<tr><td colspan="7" class="muted">暂无交易记录。</td></tr>';
      return;
    }
    body.innerHTML = rows.slice(0, 50).map(function (t) {
      var pnl = t.pnl_pct;
      var pnlCls = pnl == null ? "" : pnl >= 0 ? "ok" : "bad";
      return "<tr>" +
        '<td class="num" data-label="Time">' + esc(fmtTime(t.time)) + "</td>" +
        '<td class="sym" data-label="Symbol">' + esc(t.symbol || "—") + "</td>" +
        "<td data-label=\"Direction\">" + dirBadge(t.opinion) + "</td>" +
        '<td class="num" data-label="Conf">' + (t.confidence != null ? Math.round(t.confidence) : "—") + "</td>" +
        "<td data-label=\"Result\">" + resultBadge(t) + "</td>" +
        '<td class="num ' + pnlCls + '" data-label="P&L %">' + (pnl != null ? (pnl > 0 ? "+" : "") + pnl.toFixed(2) : "—") + "</td>" +
        '<td>' + (t.session_filename
          ? '<a class="btn sm" href="/v2/decisions/' + encodeURIComponent(t.session_filename) + '">查看</a>'
          : "") + "</td>" +
      "</tr>";
    }).join("");
  }

  function fmtTime(iso) {
    if (!iso) return "—";
    var d = new Date(iso.endsWith("Z") ? iso : iso + "Z");
    return isNaN(d.getTime()) ? iso : d.toLocaleString([], {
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

  /* ── Load ───────────────────────────────────────────── */
  getJSON("/api/performance").then(function (p) {
    renderKpis(p);
    renderEquity(p.equity_curve || []);
  }).catch(function () {});

  getJSON("/api/trades").then(function (d) {
    trades = (d.trades || []).slice().sort(function (a, b) {
      return String(b.time || "").localeCompare(String(a.time || ""));
    });
    fillSymbols();
    renderScatter(trades);
    renderTrades();
  }).catch(function () {});

  var symSel = document.getElementById("t-symbol");
  if (symSel) symSel.addEventListener("change", renderTrades);
})();
