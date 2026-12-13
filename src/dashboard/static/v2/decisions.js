/* BinaryStar dashboard v2 — Decisions list. */
(function () {
  "use strict";

  var BS = window.BSv2 || {};
  var U = BS.util || {};
  var esc = U.esc || function (v) { return String(v == null ? "" : v); };
  var price = U.price || function (v) { return v == null ? "—" : String(v); };
  var getJSON = BS.getJSON;

  var all = [];

  function fmtTime(iso) {
    if (!iso) return "—";
    var d = new Date(iso.endsWith("Z") ? iso : iso + "Z");
    return isNaN(d.getTime()) ? "—" : d.toLocaleString([], {
      month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit",
    });
  }
  function dirBadge(opinion) {
    var cls = opinion === "BULLISH" ? "bull" : opinion === "BEARISH" ? "bear" : "neutral";
    return '<span class="badge ' + cls + '">' + esc(opinion) + "</span>";
  }
  function verdictBadge(v) {
    var map = { TRADED: "bull", NO_ENTRY: "warn", NEUTRAL: "neutral", SKIPPED: "neutral" };
    return '<span class="badge ' + (map[v] || "neutral") + '">' + esc(v) + "</span>";
  }

  function current() {
    var symbol = document.getElementById("f-symbol").value;
    var verdict = document.getElementById("f-verdict").value;
    var direction = document.getElementById("f-direction").value;
    var q = (document.getElementById("f-search").value || "").trim().toLowerCase();
    return all.filter(function (s) {
      if (symbol && s.symbol !== symbol) return false;
      if (verdict && s.verdict !== verdict) return false;
      if (direction && s.opinion !== direction) return false;
      if (q) {
        var hay = [s.symbol, s.template, s.reason, s.verdict].join(" ").toLowerCase();
        if (hay.indexOf(q) === -1) return false;
      }
      return true;
    });
  }

  function render() {
    var body = document.getElementById("d-body");
    var rows = current();
    document.getElementById("d-count").textContent = rows.length + " / " + all.length + " 条";

    if (!rows.length) {
      body.innerHTML = '<tr><td colspan="8" class="muted">没有匹配的决策。</td></tr>';
      return;
    }
    body.innerHTML = rows.map(function (s) {
      return "<tr>" +
        '<td class="num" data-label="Time">' + esc(fmtTime(s.observed_at)) + "</td>" +
        '<td class="sym" data-label="Symbol">' + esc(s.symbol || "—") + "</td>" +
        "<td data-label=\"Direction\">" + dirBadge(s.opinion || "NEUTRAL") + "</td>" +
        '<td class="num" data-label="Conf">' + (s.confidence != null ? Math.round(s.confidence) : "—") + "</td>" +
        '<td class="num" data-label="RR">' + (s.rr != null ? s.rr.toFixed(2) : "—") + "</td>" +
        '<td class="muted" data-label="Template">' + esc(s.template || "—") + "</td>" +
        "<td data-label=\"Verdict\">" + verdictBadge(s.verdict) + "</td>" +
        '<td><a class="btn sm" href="/v2/decisions/' + encodeURIComponent(s.filename) + '">查看</a></td>' +
      "</tr>";
    }).join("");
  }

  function fillSymbols() {
    var sel = document.getElementById("f-symbol");
    var seen = {};
    all.forEach(function (s) { if (s.symbol) seen[s.symbol] = true; });
    Object.keys(seen).sort().forEach(function (sym) {
      var opt = document.createElement("option");
      opt.value = sym;
      opt.textContent = sym;
      sel.appendChild(opt);
    });
  }

  function load() {
    var limit = parseInt(document.getElementById("f-limit").value, 10) || 100;
    getJSON("/api/v2/sessions?limit=" + limit).then(function (d) {
      all = d.sessions || [];
      fillSymbols();
      render();
    }).catch(function () {
      document.getElementById("d-body").innerHTML =
        '<tr><td colspan="8" class="muted">加载失败。</td></tr>';
    });
  }

  ["f-symbol", "f-verdict", "f-direction", "f-search", "f-limit"].forEach(function (id) {
    var el = document.getElementById(id);
    if (!el) return;
    el.addEventListener(el.tagName === "INPUT" ? "input" : "change", function () {
      if (id === "f-limit") load(); else render();
    });
  });

  load();
})();
