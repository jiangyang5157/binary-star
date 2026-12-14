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
    var price = d.price || {};
    var symbol = d._symbol || "";

    document.getElementById("d-header").innerHTML =
      '<div class="row wrap"><span class="sym-name" style="font-size:18px">' + esc(symbol) + "</span>" +
      '<span class="mono small muted">' + esc(d.generated_at || "") + "</span>" +
      badge("macro " + (read.macro || "—"), macroCls(read.macro)) +
      badge("micro " + (read.micro || "—"), microCls(read.micro)) +
      (read.macro_confidence ? badge("conf " + read.macro_confidence, "gold") : "") +
      '<span class="spacer"></span><span class="muted small">run ' + esc(d._run_id || filename) + "</span></div>" +
      '<div class="muted small" style="margin-top:6px">price macro=' + esc(price.macro_close) +
      " micro=" + esc(price.micro_close) + "</div>";

    document.getElementById("d-read").innerHTML =
      '<p class="muted">' + esc(read.reasoning || "—") + "</p>";

    var actions = d.actions || [];
    if (!actions.length) {
      document.getElementById("d-actions").innerHTML = '<div class="muted">no actions</div>';
    } else {
      var rows = actions.map(function (a) {
        var act = a.hold ? "HOLD"
          : esc(a.direction) + " " + esc(a.order.kind) + " e=" + esc(a.order.entry) +
            " tp=" + esc(a.order.tp) + " sl=" + esc(a.order.sl) + " rr=" + esc(a.order.rr);
        return "<tr><td class='sym'>" + esc(a.strategy_id) + "</td><td><code>" +
          esc(a.strategy_version || "") + "</code></td><td>" + act +
          "</td><td class='muted'>" + esc(a.reason || "") + "</td></tr>";
      }).join("");
      document.getElementById("d-actions").innerHTML =
        '<table class="table"><thead><tr><th>strategy</th><th>version</th><th>action</th><th>reason</th></tr></thead><tbody>' +
        rows + "</tbody></table>";
    }

    var chosen = d.chosen;
    document.getElementById("d-chosen").innerHTML = chosen
      ? '<span class="badge gold">' + esc(chosen.strategy_id) + "</span> " +
        badge(chosen.direction + " " + chosen.order.kind, microCls(chosen.direction)) +
        " entry <b>" + esc(chosen.order.entry) + "</b> · tp <b>" + esc(chosen.order.tp) +
        "</b> · sl <b>" + esc(chosen.order.sl) + "</b> · rr <b>" + esc(chosen.order.rr) + "</b>"
      : '<span class="muted">HOLD — no strategy produced an order</span>';

    var charts = document.getElementById("d-charts");
    charts.innerHTML = "";
    ["macro", "micro"].forEach(function (which) {
      var fig = document.createElement("figure");
      fig.style.margin = "0";
      var img = document.createElement("img");
      img.className = "kline-img";
      img.src = "/api/snapshot/" + encodeURIComponent(symbol) + "/" + encodeURIComponent(d._run_id || filename) + "/" + which;
      img.alt = which;
      var cap = document.createElement("figcaption");
      cap.className = "small muted";
      cap.textContent = which;
      fig.appendChild(img); fig.appendChild(cap);
      charts.appendChild(fig);
    });
  }
})();
