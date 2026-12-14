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

    document.getElementById("d-header").innerHTML =
      '<div class="row wrap"><span class="sym-name" style="font-size:18px">' + esc(symbol) + "</span>" +
      '<span class="mono small muted">' + esc(d.generated_at || "") + "</span>" +
      badge("macro " + (read.macro || "—"), macroCls(read.macro)) +
      badge("micro " + (read.micro || "—"), microCls(read.micro)) +
      (read.macro_confidence ? badge("conf " + read.macro_confidence, "gold") : "") +
      '<span class="spacer"></span><span class="muted small">' + esc(d._run_id || filename) + "</span></div>";

    document.getElementById("d-read").innerHTML =
      '<p class="muted">' + esc(read.reasoning || "—") + "</p>";

    var chosen = d.chosen;
    var box = document.getElementById("d-chosen");
    if (!chosen || !chosen.order) {
      box.innerHTML = '<span class="muted">HOLD — no strategy produced an order</span>';
      return;
    }
    var res = chosen.result || {};
    var resCls = res.exit_reason === "tp" ? "bull" : res.exit_reason === "sl" ? "bear" : "neutral";
    box.innerHTML =
      '<div class="row wrap">' +
        badge(chosen.strategy_id, "gold") +
        badge(chosen.direction + " " + chosen.order.kind, microCls(chosen.direction)) +
      "</div>" +
      '<div class="kv-grid" style="margin-top:8px">' +
        '<div class="kv"><span>Entry / TP / SL</span><b class="mono">' +
          esc(chosen.order.entry) + " / " + esc(chosen.order.tp) + " / " + esc(chosen.order.sl) + "</b></div>" +
        '<div class="kv"><span>RR</span><b>' + esc(chosen.order.rr) + "</b></div>" +
        '<div class="kv"><span>Result</span><b>' + badge(res.exit_reason || "—", resCls) +
          (res.pnl_r != null ? " pnl " + esc(res.pnl_r) + "R" : "") + "</b></div>" +
        (res.exit_reason === "tp" || res.exit_reason === "sl"
          ? '<div class="kv"><span>Exit price</span><b class="mono">' + esc(res.exit_price) + "</b></div>"
          : "") +
      "</div>";
  }
})();
