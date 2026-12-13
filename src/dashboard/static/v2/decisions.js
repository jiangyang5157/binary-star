/* BinaryStar dashboard v2 — Decisions list. */
(function () {
  "use strict";

  var BS = window.BSv2 || {};
  var U = BS.util || {};
  var esc = U.esc || function (v) { return String(v == null ? "" : v); };
  var getJSON = BS.getJSON;
  var parseDate = U.parseDate || function (v) { return new Date(v); };

  var all = [];
  var page = 0;
  var limit = 50;
  var total = 0;
  var outcomeByFile = {};

  function fmtTime(iso) {
    if (!iso) return "—";
    var d = parseDate(iso);
    return !d || isNaN(d.getTime()) ? "—" : d.toLocaleString([], {
      month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit",
    });
  }
  function dirBadge(opinion) {
    var cls = opinion === "BULLISH" ? "bull" : opinion === "BEARISH" ? "bear" : "neutral";
    return '<span class="badge ' + cls + '">' + esc(opinion) + "</span>";
  }
  var TEMPLATE_DESC = {
    pullback: "强趋势但价格过伸：等回踩结构节点后顺势进场",
    dle_mean_reversion: "震荡/无强趋势：从价值区边界回归 POC",
    hit_and_run: "Chaos 行情：从清算簇附近快速进出",
  };

  function templateCell(t) {
    if (!t) return '<span class="muted">—</span>';
    var desc = TEMPLATE_DESC[t];
    return '<span class="tpl" title="' + esc(t + (desc ? " — " + desc : "")) + '">' + esc(t) + "</span>";
  }

  function outcomeBadge(s) {
    var t = outcomeByFile[s.filename];
    if (!t) return '<span class="muted">—</span>';
    if (!t.is_filled) return '<span class="badge neutral">UNFILLED</span>';
    var r = String(t.tp_sl_result || "").toUpperCase();
    if (r.indexOf("TP") === 0) return '<span class="badge bull">TP</span>';
    if (r.indexOf("SL") === 0) return '<span class="badge bear">SL</span>';
    return '<span class="badge neutral">NEITHER</span>';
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
        var hay = [s.symbol, s.template, s.verdict, s.opinion].join(" ").toLowerCase();
        if (hay.indexOf(q) === -1) return false;
      }
      return true;
    });
  }

  function renderPager() {
    var box = document.getElementById("d-pager");
    if (!box) return;
    var first = total ? page * limit + 1 : 0;
    var last = Math.min(total, (page + 1) * limit);
    box.innerHTML =
      '<button class="btn sm" id="d-prev"' + (page === 0 ? " disabled" : "") + ">← 上一页</button>" +
      '<span class="small muted">' + first + "–" + last + " / " + total + " · 第 " + (page + 1) + " 页</span>" +
      '<button class="btn sm" id="d-next"' + ((page + 1) * limit >= total ? " disabled" : "") + ">下一页 →</button>";
    var prev = document.getElementById("d-prev");
    var next = document.getElementById("d-next");
    if (prev) prev.onclick = function () { if (page > 0) { page -= 1; load(); } };
    if (next) next.onclick = function () { if ((page + 1) * limit < total) { page += 1; load(); } };
  }

  function render() {
    var body = document.getElementById("d-body");
    var rows = current();
    var count = document.getElementById("d-count");
    if (count) {
      count.textContent = rows.length + " / " + all.length + " 条（本页）· 共 " + total;
    }

    if (!rows.length) {
      body.innerHTML = '<tr><td colspan="9" class="muted">没有匹配的决策。</td></tr>';
    } else {
      body.innerHTML = rows.map(function (s) {
        return "<tr>" +
          '<td class="num" data-label="Time">' + esc(fmtTime(s.observed_at)) + "</td>" +
          '<td class="sym" data-label="Symbol">' + esc(s.symbol || "—") + "</td>" +
          '<td data-label="Direction">' + dirBadge(s.opinion || "NEUTRAL") + "</td>" +
          '<td class="num" data-label="Quality">' + (s.confidence != null ? Math.round(s.confidence) : "—") + "</td>" +
          '<td class="num" data-label="RR">' + (s.rr != null ? s.rr.toFixed(2) : "—") + "</td>" +
          '<td data-label="剧本">' + templateCell(s.template) + "</td>" +
          '<td data-label="Verdict">' + verdictBadge(s.verdict) + "</td>" +
          '<td data-label="Outcome">' + outcomeBadge(s) + "</td>" +
          '<td><a class="btn sm" href="/v2/decisions/' + encodeURIComponent(s.filename) + '">查看</a></td>' +
        "</tr>";
      }).join("");
    }
    renderPager();
  }

  function fillSymbols() {
    var sel = document.getElementById("f-symbol");
    var seen = {};
    all.forEach(function (s) { if (s.symbol) seen[s.symbol] = true; });
    Object.keys(seen).sort().forEach(function (sym) {
      if (sel.querySelector('option[value="' + sym + '"]')) return;
      var opt = document.createElement("option");
      opt.value = sym;
      opt.textContent = sym;
      sel.appendChild(opt);
    });
  }

  function load() {
    limit = parseInt(document.getElementById("f-limit").value, 10) || 50;
    var offset = page * limit;
    getJSON("/api/v2/sessions?limit=" + limit + "&offset=" + offset).then(function (d) {
      all = d.sessions || [];
      total = d.total || 0;
      fillSymbols();
      render();
    }).catch(function () {
      document.getElementById("d-body").innerHTML =
        '<tr><td colspan="9" class="muted">加载失败。</td></tr>';
    });
  }

  ["f-symbol", "f-verdict", "f-direction", "f-search"].forEach(function (id) {
    var el = document.getElementById(id);
    if (el) el.addEventListener(el.tagName === "INPUT" ? "input" : "change", render);
  });
  var limitSel = document.getElementById("f-limit");
  if (limitSel) {
    limitSel.addEventListener("change", function () { page = 0; load(); });
  }

  getJSON("/api/trades").then(function (d) {
    (d.trades || []).forEach(function (t) {
      if (t.session_filename) outcomeByFile[t.session_filename] = t;
    });
    render();
  }).catch(function () {});

  load();
})();
