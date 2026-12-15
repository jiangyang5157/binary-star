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
  function fmtTime(iso) {
    if (!iso) return "—";
    var d = new Date(iso);
    if (isNaN(d.getTime())) return String(iso);
    return d.toLocaleString([], {
      year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit",
    });
  }
  function kv(label, valueHtml) {
    return '<div class="kv"><span>' + esc(label) + "</span><b>" + valueHtml + "</b></div>";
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
    if (reason === "open") return { label: "未平仓（open）", cls: "neutral" };
    if (reason === "timeout") return { label: "超时平仓（旧规则）", cls: "neutral" };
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
    var ref = num(d.reference_price);
    var ex = exitInfo(order, res);

    /* ── Header ── */
    document.getElementById("d-header").innerHTML =
      '<div class="dec-head">' +
        '<span class="dec-symbol">' + esc(symbol) + "</span>" +
        '<span class="dec-time">' + esc(fmtTime(d.generated_at)) + "</span>" +
        '<span class="dec-badges">' +
          badge("macro " + (read.macro || "—"), macroCls(read.macro)) +
          badge("micro " + (read.micro || "—"), microCls(read.micro)) +
          (read.macro_confidence ? badge("conf " + read.macro_confidence, "gold") : "") +
        "</span>" +
        '<span class="dec-result">' +
          (chosen ? badge(ex.label, ex.cls) : badge("HOLD", "neutral")) +
          (res.pnl_r != null ? '<span class="dec-pnl ' + (res.pnl_r >= 0 ? "ok" : "bad") + '">' + rfmt(res.pnl_r) + "</span>" : "") +
        "</span>" +
      "</div>" +
      '<div class="dec-meta">' +
        (chosen
          ? badge(chosen.strategy_id, "gold") + badge((order && order.kind || "").toUpperCase(), "neutral") +
            badge(chosen.direction, microCls(chosen.direction))
          : '<span class="muted">未产生订单</span>') +
        (ref != null ? '<span class="dec-sub">当时价 ' + money(ref) + "</span>" : "") +
      "</div>";

    /* ── Order ── */
    var orderBox = document.getElementById("d-order");
    if (!order) {
      orderBox.innerHTML = '<span class="muted">—</span>';
    } else {
      var risk = num(order.entry) != null && num(order.sl) != null
        ? Math.abs(num(order.entry) - num(order.sl)) : null;
      orderBox.innerHTML =
        laneHtml(order, res) +
        '<div class="kv-grid" style="margin-top:10px">' +
          kv("方向", badge(order.direction || "—", microCls(order.direction))) +
          kv("类型", esc((order.kind || "").toUpperCase())) +
          kv("Entry", money(order.entry)) +
          kv("TP", '<span style="color:var(--bull)">' + money(order.tp) + "</span>") +
          kv("SL（初始）", '<span style="color:var(--bear)">' + money(order.sl) + "</span>") +
          kv("RR", order.rr != null ? Number(order.rr).toFixed(2) : "—") +
          kv("Risk（1R）", risk != null ? money(risk) : "—") +
          kv("当时价", ref != null ? money(ref) : "—") +
        "</div>";
    }

    /* ── Outcome（回测模拟） ── */
    var outBox = document.getElementById("d-outcome");
    if (!chosen) {
      outBox.innerHTML = '<span class="muted">HOLD — 没有订单，无成交</span>';
    } else if (!chosen.result) {
      outBox.innerHTML = '<span class="muted">audit 未落盘 — 待定（open：已成交还没碰 TP/SL；或 pending：forward 数据还不够）</span>';
    } else {
      var improved = ex.label === "追踪止损（锁利）";
      outBox.innerHTML =
        '<div class="kv-grid">' +
          kv("状态", res.filled ? badge("已成交", "bull") : badge("未成交", "neutral")) +
          kv("退出原因", badge(ex.label, ex.cls)) +
          kv("Exit", money(res.exit_price)) +
          kv("PnL", '<span class="' + (res.pnl_r >= 0 ? "ok" : "bad") + '">' + rfmt(res.pnl_r) + "</span>") +
          kv("MAE / MFE", (res.mae_r != null ? Number(res.mae_r).toFixed(2) + "R / " + Number(res.mfe_r).toFixed(2) + "R" : "—")) +
          kv("Bars held / to fill", (res.bars_held != null ? res.bars_held : "—") + " / " + (res.bars_to_fill != null ? res.bars_to_fill : "—")) +
        "</div>" +
        (improved
          ? '<div class="notice dec-note">初始 SL ' + money(order.sl) + " → 追踪止损把止损移到 <b>" +
            money(res.exit_price) + "</b>，锁利 <b>" + rfmt(res.pnl_r) + "</b>。</div>"
          : "");
    }

    /* ── Actions（仲裁前各策略动作） ── */
    var actBox = document.getElementById("d-actions");
    if (actBox) {
      var actions = d.actions || [];
      actBox.innerHTML = actions.length ? actions.map(function (a) {
        var o = a.order || {};
        var isChosen = chosen && chosen.strategy_id === a.strategy_id;
        var body = a.hold
          ? '<span class="badge neutral">HOLD</span> <span class="small muted">' + esc(a.reason || "—") + "</span>"
          : '<span class="badge ' + microCls(o.direction) + '">' + esc((o.direction || "") + " " + (o.kind || "")) + "</span>" +
            ' <span class="mono small">e=' + esc(o.entry) + " tp=" + esc(o.tp) + " sl=" + esc(o.sl) + " rr=" + esc(o.rr) + "</span>" +
            (a.reason ? ' <span class="small muted">' + esc(a.reason) + "</span>" : "");
        return '<div class="kv"><span>' + esc(a.strategy_id) +
          (isChosen ? ' <span class="badge gold">chosen</span>' : "") + '</span><b>' + body + "</b></div>";
      }).join("") : '<span class="muted">—</span>';
    }

    /* ── Read ── */
    document.getElementById("d-read").innerHTML =
      '<div class="row" style="gap:8px;margin-bottom:8px">' +
        badge("macro " + (read.macro || "—"), macroCls(read.macro)) +
        badge("micro " + (read.micro || "—"), microCls(read.micro)) +
        (read.macro_confidence ? badge("conf " + read.macro_confidence, "gold") : "") +
      "</div>" +
      '<p class="muted" style="margin:0">' + esc(read.reasoning || "—") + "</p>";
  }
})();
