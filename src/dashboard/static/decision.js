"use strict";
(function () {
  var root = document.getElementById("decision-root");
  if (!root) return;
  var filename = root.getAttribute("data-filename");

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function badge(text, cls) {
    return '<span class="badge ' + cls + '">' + esc(text) + "</span>";
  }
  function macroCls(m) {
    return m === "TREND_UP" ? "bull" : m === "TREND_DOWN" ? "bear" : m === "RANGE" ? "warn" : "neutral";
  }
  function microCls(m) {
    if (!m) return "neutral";
    return m.indexOf("LONG") === 0 ? "bull" : m.indexOf("SHORT") === 0 ? "bear" : "neutral";
  }
  function num(v) {
    if (v == null) return null;
    var n = Number(v);
    return isFinite(n) ? n : null;
  }
  function money(v) {
    var n = num(v);
    return n == null ? "—" : n.toLocaleString(undefined, { maximumFractionDigits: 2 });
  }
  function rfmt(v) {
    var n = num(v);
    return n == null ? "—" : (n >= 0 ? "+" : "") + n.toFixed(2) + "R";
  }

  /* 退出类型：TP / 追踪止损（锁利）/ 初始止损 / 超时 / 未成交 */
  function exitInfo(order, res) {
    if (!res) return { label: "—", cls: "neutral" };
    if (!res.filled) return { label: "未成交", cls: "neutral" };
    var reason = String(res.exit_reason || "");
    if (reason === "tp") return { label: "TP 止盈", cls: "bull" };
    if (reason === "sl") {
      var improved = order && (order.direction === "SHORT"
        ? num(res.exit_price) < num(order.sl)
        : num(res.exit_price) > num(order.sl));
      return improved ? { label: "追踪止损（锁利）", cls: "warn" } : { label: "初始止损", cls: "bear" };
    }
    if (reason === "timeout") return { label: "超时平仓", cls: "neutral" };
    return { label: String(reason).toUpperCase() || "—", cls: "neutral" };
  }

  /* 价格 lane：TP / Entry / SL / Exit 在数轴上的位置 */
  function laneHtml(order, res) {
    var vals = [order.tp, order.entry, order.sl, res.exit_price]
      .filter(function (v) { return num(v) != null; })
      .map(Number);
    if (vals.length < 2) return "";
    var lo = Math.min.apply(null, vals), hi = Math.max.apply(null, vals);
    var span = hi - lo || 1;
    function pct(v) { return ((Number(v) - lo) / span) * 100; }
    function dot(v, cls, title) {
      if (num(v) == null) return "";
      var p = Math.max(2, Math.min(98, pct(v)));
      return '<span class="lane-dot ' + cls + '" style="left:' + p.toFixed(1) + '%" title="' +
        esc(title + " " + money(v)) + '"></span>';
    }
    return '<div class="lane-row">' +
      '<span class="lane-lbl tp">TP ' + money(order.tp) + "</span>" +
      '<div class="lane"><div class="lane-track"></div>' +
        dot(order.tp, "tp", "TP") +
        dot(order.entry, "entry", "Entry") +
        dot(order.sl, "sl", "SL") +
        dot(res.exit_price, "exit", "Exit") +
      "</div>" +
      '<span class="lane-lbl sl">SL ' + money(order.sl) + "</span>" +
      "</div>";
  }

  fetch("/api/decisions/" + encodeURIComponent(filename))
    .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
    .then(render)
    .catch(function (e) {
      document.getElementById("d-header").innerHTML =
        '<div class="notice">加载失败: ' + esc(String(e)) + "</div>";
    });

  function render(d) {
    var read = d.read || {};
    var symbol = d._symbol || "";
    var chosen = d.chosen;
    var order = (chosen && chosen.order) || null;
    var res = (chosen && chosen.result) || {};
    var ex = exitInfo(order, res);

    document.getElementById("d-header").innerHTML =
      '<div class="row wrap"><span class="sym-name" style="font-size:18px">' + esc(symbol) + "</span>" +
      '<span class="mono small muted">' + esc(d.generated_at || "") + "</span>" +
      badge("macro " + (read.macro || "—"), macroCls(read.macro)) +
      badge("micro " + (read.micro || "—"), microCls(read.micro)) +
      (read.macro_confidence ? badge("conf " + read.macro_confidence, "gold") : "") +
      '<span class="spacer"></span>' +
      (chosen ? badge(ex.label, ex.cls) : badge("HOLD", "neutral")) +
      (res.pnl_r != null ? '<span class="lane-r ' + (res.pnl_r >= 0 ? "ok" : "bad") + '">' + rfmt(res.pnl_r) + "</span>" : "") +
      '<span class="muted small mono">' + esc(d._run_id || filename) + "</span></div>";

    document.getElementById("d-read").innerHTML =
      '<p class="muted" style="margin:0">' + esc(read.reasoning || "—") + "</p>";

    var box = document.getElementById("d-chosen");
    if (!chosen || !order) {
      box.innerHTML = '<span class="muted">HOLD — no strategy produced an order</span>';
      return;
    }
    var risk = num(order.entry) != null && num(order.sl) != null
      ? Math.abs(num(order.entry) - num(order.sl)) : null;

    box.innerHTML =
      '<div class="row wrap" style="gap:8px">' +
        badge(chosen.strategy_id || "—", "gold") +
        badge((order.kind || "").toUpperCase(), "neutral") +
        badge(chosen.direction || "—", microCls(chosen.direction)) +
        '<span class="spacer"></span>' +
        badge(ex.label, ex.cls) +
        (res.pnl_r != null ? '<span class="lane-r ' + (res.pnl_r >= 0 ? "ok" : "bad") + '">' + rfmt(res.pnl_r) + "</span>" : "") +
      "</div>" +
      laneHtml(order, res) +
      '<div class="kv-grid" style="margin-top:10px">' +
        '<div class="kv"><span>Entry</span><b class="mono">' + money(order.entry) + "</b></div>" +
        '<div class="kv"><span>TP</span><b class="mono" style="color:var(--bull)">' + money(order.tp) + "</b></div>" +
        '<div class="kv"><span>SL（初始）</span><b class="mono" style="color:var(--bear)">' + money(order.sl) + "</b></div>" +
        '<div class="kv"><span>RR</span><b>' + (order.rr != null ? Number(order.rr).toFixed(2) : "—") + "</b></div>" +
        '<div class="kv"><span>Risk（1R）</span><b class="mono">' + (risk != null ? money(risk) : "—") + "</b></div>" +
        '<div class="kv"><span>Exit（实际）</span><b class="mono">' + money(res.exit_price) + "</b></div>" +
        '<div class="kv"><span>PnL</span><b class="' + (res.pnl_r >= 0 ? "ok" : "bad") + '">' + rfmt(res.pnl_r) + "</b></div>" +
        '<div class="kv"><span>MAE / MFE</span><b class="mono">' +
          (res.mae_r != null ? Number(res.mae_r).toFixed(2) + "R / " + Number(res.mfe_r).toFixed(2) + "R" : "—") + "</b></div>" +
        '<div class="kv"><span>Bars held / to fill</span><b class="mono">' +
          (res.bars_held != null ? res.bars_held : "—") + " / " + (res.bars_to_fill != null ? res.bars_to_fill : "—") + "</b></div>" +
      "</div>" +
      (ex.label === "追踪止损（锁利）"
        ? '<div class="notice" style="margin-top:10px">初始 SL ' + money(order.sl) + " → 追踪止损把止损移到 <b>" +
          money(res.exit_price) + "</b>，锁利 <b>" + rfmt(res.pnl_r) + "</b>。</div>"
        : "");
  }
})();
